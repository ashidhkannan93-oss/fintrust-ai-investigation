"""Google ADK execution adapter for the investigation pipeline."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy


def execute(run_id: str, initial: dict, stages: dict, tools: dict) -> dict:
    """Run the ordered specialists and return their committed session state."""
    from google.adk.agents import BaseAgent
    from google.adk.events import Event
    from google.adk.events.event_actions import EventActions
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.adk.tools import FunctionTool
    from google.adk.tools.tool_context import ToolContext
    from google.genai import types

    registry = {name: FunctionTool(func=fn) for name, fn in tools.items()}

    class Specialist(BaseAgent):
        async def _run_async_impl(self, ctx):
            loop = asyncio.get_running_loop()
            context = ToolContext(invocation_context=ctx)

            def bind(tool):
                def invoke(**kwargs):
                    call = tool.run_async(args=kwargs, tool_context=context)
                    return asyncio.run_coroutine_threadsafe(call, loop).result()

                return invoke

            # Leave the runner loop free to handle tool calls from the stage.
            updates = await asyncio.to_thread(
                stages[self.name],
                deepcopy(ctx.session.state),
                {name: bind(tool) for name, tool in registry.items()},
            )
            yield Event(
                invocation_id=ctx.invocation_id,
                author=self.name,
                branch=ctx.branch,
                actions=EventActions(state_delta=updates),
            )

    class Coordinator(BaseAgent):
        async def _run_async_impl(self, ctx):
            for specialist in self.sub_agents:
                async for event in specialist.run_async(ctx):
                    yield event
                    if event.error_code:
                        return

    async def run():
        pipeline = Coordinator(
            name="investigation",
            sub_agents=[Specialist(name=name) for name in stages],
        )
        sessions = InMemorySessionService()
        app_name = "fintrust"
        key = {"user_id": "investigator", "session_id": run_id}
        await sessions.create_session(app_name=app_name, state=deepcopy(initial), **key)
        runner = Runner(agent=pipeline, app_name=app_name, session_service=sessions)
        message = types.Content(role="user", parts=[types.Part(text="Run investigation")])
        async for event in runner.run_async(new_message=message, **key):
            if event.error_code:
                raise RuntimeError(event.error_message or event.error_code)

        session = await sessions.get_session(app_name=app_name, **key)
        if session is None:
            raise RuntimeError(f"Missing ADK session for run {run_id}")
        return session.state

    # A synchronous caller may already be inside an event loop.
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(run())
    with ThreadPoolExecutor(max_workers=1) as worker:
        return worker.submit(asyncio.run, run()).result()
