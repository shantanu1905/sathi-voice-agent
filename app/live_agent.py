"""One voice call = one Gemini Live session.

This class knows nothing about browsers or phones. A transport (WebSocket today, Twilio later)
just supplies three things:
    audio_in    asyncio.Queue of 16 kHz PCM16 mono bytes from the caller (None = hang up)
    send_audio  async callable that plays 24 kHz PCM16 mono bytes to the caller
    send_event  async callable for UI events (transcripts, tool calls, interruptions)
"""
import asyncio
import logging
from typing import Awaitable, Callable

from google.genai import types

from app import config
from app.mcp_hub import MCPHub
from app.prompts import build_system_prompt

log = logging.getLogger("live_agent")

SendAudio = Callable[[bytes], Awaitable[None]]
SendEvent = Callable[[dict], Awaitable[None]]


class LiveVoiceAgent:
    def __init__(self, hub: MCPHub, caller_context: str = ""):
        self.hub = hub
        self.caller_context = caller_context
        self.client = config.make_client()
        # Collected for memory: save these when the call ends (see app/memory.py)
        self.transcript: list[dict] = []
        self.tool_log: list[dict] = []
        self._buffers = {"user": "", "agent": ""}

    # ------------------------------------------------------------------ setup
    def _build_config(self) -> types.LiveConnectConfig:
        return types.LiveConnectConfig(
            response_modalities=["AUDIO"],
            system_instruction=build_system_prompt(self.caller_context),
            tools=[types.Tool(function_declarations=self.hub.function_declarations)],
            # Ask Gemini to also send text of what was said, for the UI and for saving memory
            input_audio_transcription=types.AudioTranscriptionConfig(),
            output_audio_transcription=types.AudioTranscriptionConfig(),
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=config.VOICE)
                )
            ),
        )

    # ------------------------------------------------------------------ main loop
    async def run(self, audio_in: asyncio.Queue, send_audio: SendAudio, send_event: SendEvent) -> None:
        async with self.client.aio.live.connect(model=config.LIVE_MODEL, config=self._build_config()) as session:
            if config.GREET_ON_START:
                await session.send_realtime_input(text="The call just connected. Greet the caller in one short sentence.")

            tasks = [
                asyncio.create_task(self._pump_mic(session, audio_in)),
                asyncio.create_task(self._pump_model(session, send_audio, send_event)),
            ]
            try:
                done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    task.result()  # re-raise errors from whichever loop finished first
            finally:
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
                self._flush_transcript()

    async def _pump_mic(self, session, audio_in: asyncio.Queue) -> None:
        """Caller audio -> Gemini. Gemini does its own voice-activity detection."""
        while True:
            chunk = await audio_in.get()
            if chunk is None:  # caller hung up
                return
            await session.send_realtime_input(
                audio=types.Blob(data=chunk, mime_type=f"audio/pcm;rate={config.MIC_SAMPLE_RATE}")
            )

    async def _pump_model(self, session, send_audio: SendAudio, send_event: SendEvent) -> None:
        """Gemini -> caller: audio, transcripts, interruptions, tool calls."""
        while True:  # session.receive() yields one model turn at a time, so loop forever
            async for msg in session.receive():
                content = msg.server_content
                if content:
                    if content.model_turn:  # agent audio arrives as inline_data parts
                        for part in content.model_turn.parts or []:
                            if part.inline_data and part.inline_data.data:
                                await send_audio(part.inline_data.data)
                    if content.interrupted:  # caller barged in: tell the client to stop playing
                        self._flush_transcript()
                        await send_event({"type": "interrupted"})
                    if content.input_transcription and content.input_transcription.text:
                        await self._on_text("user", content.input_transcription.text, send_event)
                    if content.output_transcription and content.output_transcription.text:
                        await self._on_text("agent", content.output_transcription.text, send_event)
                    if content.turn_complete:
                        self._flush_transcript()
                        await send_event({"type": "turn_complete"})

                if msg.tool_call:
                    await self._handle_tool_calls(session, msg.tool_call, send_event)

    # ------------------------------------------------------------------ tools
    async def _handle_tool_calls(self, session, tool_call, send_event: SendEvent) -> None:
        responses = []
        for fc in tool_call.function_calls or []:
            args = dict(fc.args or {})
            await send_event({"type": "tool_call", "name": fc.name, "args": args})
            result = await self.hub.call(fc.name, args)
            await send_event({"type": "tool_result", "name": fc.name, "result": result})
            self.tool_log.append({"name": fc.name, "args": args, "result": result})
            responses.append(types.FunctionResponse(id=fc.id, name=fc.name, response=result))
        if responses:
            await session.send_tool_response(function_responses=responses)

    # ------------------------------------------------------------------ transcript helpers
    async def _on_text(self, role: str, text: str, send_event: SendEvent) -> None:
        other = "agent" if role == "user" else "user"
        if self._buffers[other]:  # speaker changed: close the other side's line first
            self._flush_transcript()
        self._buffers[role] += text
        await send_event({"type": role, "text": text})

    def _flush_transcript(self) -> None:
        for role in ("user", "agent"):
            text = self._buffers[role].strip()
            if text:
                self.transcript.append({"role": role, "text": text})
            self._buffers[role] = ""
