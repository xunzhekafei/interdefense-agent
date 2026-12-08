"""CLI 命令注册表与内置会话命令。

命令处理通过 CommandContext 注入会话/保存/模型调用，不反向依赖 agent.py。
新增命令时在模块里调用 register_command() 即可。
"""

from dataclasses import dataclass


@dataclass
class CommandContext:
    get_session: object
    set_session: object
    save_session: object
    clear_session: object
    ask: object
    lock: object
    get_user: object
    set_user: object
    user_notice: object
    get_pressure: object
    set_pressure: object
    pressure_notice: object
    pressure_levels: tuple
    default_pressure: str
    handle_goal: object


_CUSTOM: list[tuple[str, object]] = []


def register_command(prefix: str, handler) -> None:
    """注册自定义 CLI 命令；handler(ctx, text) 返回是否已处理。"""
    _CUSTOM.append((prefix.lower(), handler))


def handle_user(ctx: CommandContext, text: str) -> str | None:
    name = text[len("/user"):].strip()
    if not name:
        print(f"[Session] 当前候选人：{ctx.get_user() or '未设置（用 /user 名字 设置）'}")
        return None
    ctx.set_user(name)
    print(f"[Session] 候选人已设置：{name}")
    return ctx.user_notice()


def handle_pressure(ctx: CommandContext, text: str) -> str | None:
    value = text[len("/pressure"):].strip()
    current = ctx.get_pressure()
    if not value:
        print(f"[Session] 当前压力档位：{current}（可选：{'、'.join(ctx.pressure_levels)}）")
        return None
    if value not in ctx.pressure_levels:
        print(f"[Session] 档位只能是：{'、'.join(ctx.pressure_levels)}")
        return None
    ctx.set_pressure(value)
    print(f"[Session] 压力档位已设为：{value}")
    return ctx.pressure_notice(value)


def dispatch(ctx: CommandContext, text: str) -> bool:
    """处理一条内置/已注册命令；返回 True 表示已消费。"""
    lowered = text.lower()
    if text.startswith("/user"):
        notice = handle_user(ctx, text)
        if notice:
            ctx.get_session().append({"role": "user", "content": notice})
            ctx.save_session()
        return True
    if text.startswith("/pressure"):
        notice = handle_pressure(ctx, text)
        if notice:
            ctx.get_session().append({"role": "user", "content": notice})
            ctx.save_session()
        return True
    if lowered in ("/clear", "/new"):
        ctx.set_session(ctx.clear_session())
        print("[Session] 已清空当前会话（长期记忆 .memory/ 不受影响）")
        if ctx.get_user():
            ctx.get_session().append({"role": "user", "content": ctx.user_notice()})
            ctx.save_session()
        if ctx.get_pressure() != ctx.default_pressure:
            ctx.get_session().append({"role": "user", "content": ctx.pressure_notice()})
            ctx.save_session()
        return True
    if text.startswith("/goal"):
        condition = ctx.handle_goal(text)
        if condition:
            with ctx.lock:
                ctx.set_session(ctx.ask(condition, ctx.get_session()))
            ctx.save_session()
        return True
    for prefix, handler in reversed(_CUSTOM):
        if lowered.startswith(prefix):
            handler(ctx, text)
            return True
    return False
