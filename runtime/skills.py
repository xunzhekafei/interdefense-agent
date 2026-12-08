"""技能加载与 system prompt 组装。"""

import pathlib


# ---------- Skills：用到时再加载（参考 learn-claude-code s07） ----------
# system prompt 只放技能目录（name + description），完整 SKILL.md 由 load_skill 按需读取，
# 避免无关文档常驻上下文。每个技能 = skills/<名称>/SKILL.md，开头带 --- name/description ---。
class SkillLoader:
    """启动时扫描 skills/*/SKILL.md 建注册表，提供目录和按名加载。"""

    def __init__(self, skills_dir: pathlib.Path) -> None:
        self.skills_dir = skills_dir
        self.skills: dict[str, dict] = {}

    def scan(self) -> None:
        self.skills.clear()
        if not self.skills_dir.is_dir():
            return  # 没有 skills 目录就不加载，不影响启动
        root = self.skills_dir.resolve()
        for manifest in sorted(self.skills_dir.glob("*/SKILL.md")):
            if not manifest.is_file() or not manifest.resolve().is_relative_to(root):
                continue
            content = manifest.read_text(encoding="utf-8")
            metadata, body = self._parse_frontmatter(content)
            raw_name = metadata.get("name", "")
            name = str(raw_name).strip() or manifest.parent.name
            raw_desc = metadata.get("description", "")
            description = str(raw_desc).strip() or body.split("\n", 1)[0]
            self.skills[name] = {
                "name": name,
                "description": description,
                "content": content,
            }

    def catalog(self) -> str:
        """只输出名称和描述（放进 system prompt 的部分）。"""
        if not self.skills:
            return "（暂无技能）"
        return "\n".join(
            f"- {s['name']}: {s['description']}"
            for s in self.skills.values()
        )

    def load(self, name: str) -> str:
        """按名称返回完整 SKILL.md。name 只在注册表里查，绝不当作文件路径。"""
        skill = self.skills.get(name)
        if skill:
            return skill["content"]
        available = ", ".join(self.skills) or "无"
        return f"错误：未知技能 '{name}'。可用技能：{available}"

    @staticmethod
    def _parse_frontmatter(content: str) -> tuple[dict, str]:
        """解析开头的 --- --- frontmatter（只支持 key: value 行，够用即可）。"""
        if not content.startswith("---"):
            return {}, content
        lines = content.splitlines()
        metadata: dict = {}
        i = 1
        while i < len(lines) and lines[i].strip() != "---":
            if ":" in lines[i]:
                key, _, value = lines[i].partition(":")
                metadata[key.strip()] = value.strip()
            i += 1
        return metadata, "\n".join(lines[i + 1:])


ROOT = pathlib.Path(__file__).resolve().parent.parent
SKILL_LOADER = SkillLoader(ROOT / "skills")
SKILL_LOADER.scan()


def _base_prompt(identity: str) -> str:
    """把固定的 agent 指令 + 技能目录拼成 system prompt。"""
    return (
        identity
        + "\n\n可用技能：\n"
        + SKILL_LOADER.catalog()
        + "\n\n当任务涉及某个技能时，先调用 load_skill 读取完整说明再执行。"
    )


# 系统提示词：定义 agent 的角色和行为（技能目录在启动时扫描追加）
SYSTEM_PROMPT = _base_prompt(
    "你是一个乐于助人的助手。需要计算、查询时间、读写文件或执行命令时，请使用提供的工具。"
    "面对复杂任务时，先用 todo 工具列出执行步骤（全部标记 pending），每完成一步就更新状态。"
    "跨会话的大任务用 task 系列工具跟踪：先 create_task 建好所有节点，"
    "再用它返回的 ID 调 update_task 添加依赖；依赖全部完成的任务才能 claim_task 认领，"
    "做完用 complete_task 收尾。"
    "当工作适合并行时（多个独立方向），先向用户提出一个小团队的分工方案"
    "（谁做什么、是否需要独立目录），等用户确认后才能调用 spawn_teammate；"
    "未经确认不要启动队友。启动队友后结束本轮即可，运行时会自动把队友的结果事件送达，"
    "不要反复调 list_teammates 等结果。"
    "当有 /goal 目标时：运行验证命令后，把命令和它的结果/退出码明确写进对话，"
    "让独立判断器能够检查目标是否真的完成。"
)


