"""主模型编排器 (Orchestrator)

LLM驱动的智能调度器，替代硬编码的pipeline顺序执行。
职责：
1. 接收用户请求（文本+图像）
2. 调用LLM理解任务意图
3. 动态决策调用哪些Skill、以什么顺序
4. 管理对话上下文和记忆
5. 聚合结果生成最终响应

架构：
    用户请求 → Orchestrator → LLM决策 → Skill调度 → 结果聚合 → 响应

支持模式：
- pipeline模式：保持原有5-Skill顺序流水线（兼容现有代码）
- agent模式：LLM动态决策，支持条件分支、并行执行、跳过步骤
"""

import json
import time
import logging
import os
from typing import Dict, List, Optional, Any, Callable
from dataclasses import dataclass, field, asdict
from enum import Enum
from pathlib import Path

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════
# 1. Skill 注册表
# ═══════════════════════════════════════════════════════════════

class SkillCategory(Enum):
    """Skill 功能分类"""
    PREPROCESS = "preprocess"       # 预处理
    CLASSIFY = "classify"           # 分类
    SEVERITY = "severity"           # 严重程度评估
    CALIBRATE = "calibrate"         # 校准
    AGGREGATE = "aggregate"         # 结果聚合
    GATEWAY = "gateway"             # 数据接入
    REPORT = "report"               # 报告生成


@dataclass
class SkillMeta:
    """Skill 元数据，用于向LLM描述Skill能力"""
    name: str                       # Skill 名称
    category: SkillCategory         # 功能分类
    description: str                # 功能描述（给LLM看）
    input_types: List[str]          # 接受的输入类型
    output_types: List[str]         # 输出类型
    dependencies: List[str] = field(default_factory=list)  # 依赖的前置Skill
    optional: bool = False          # 是否可选（LLM可跳过）
    parallel_safe: bool = False     # 是否可与其他Skill并行执行


class SkillRegistry:
    """Skill 注册表：管理所有可用Skill的元数据和调用入口"""

    def __init__(self):
        self._skills: Dict[str, SkillMeta] = {}
        self._handlers: Dict[str, Callable] = {}

    def register(self, meta: SkillMeta, handler: Callable):
        """注册一个Skill"""
        self._skills[meta.name] = meta
        self._handlers[meta.name] = handler
        logger.info(f"Registered skill: {meta.name} ({meta.category.value})")

    def get_meta(self, name: str) -> Optional[SkillMeta]:
        return self._skills.get(name)

    def get_handler(self, name: str) -> Optional[Callable]:
        return self._handlers.get(name)

    def list_skills(self) -> List[SkillMeta]:
        return list(self._skills.values())

    def describe_for_llm(self) -> str:
        """生成给LLM看的Skill能力描述"""
        lines = ["可用的检测技能：\n"]
        for meta in self._skills.values():
            deps = f" (依赖: {', '.join(meta.dependencies)})" if meta.dependencies else ""
            opt = " [可选]" if meta.optional else ""
            lines.append(
                f"- **{meta.name}** [{meta.category.value}]{opt}{deps}\n"
                f"  {meta.description}\n"
                f"  输入: {', '.join(meta.input_types)} → 输出: {', '.join(meta.output_types)}\n"
            )
        return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════
# 2. 四层记忆系统
# ═══════════════════════════════════════════════════════════════

@dataclass
class MemoryContext:
    """四层记忆上下文"""
    soul: str = ""          # SOUL.md: 系统人格和行为规则
    tools: str = ""         # TOOLS.md: 可用工具描述
    user: str = ""          # USER.md: 用户偏好和上下文
    session: List[Dict] = field(default_factory=list)  # 会话历史

    def to_prompt_context(self) -> str:
        """组装为LLM prompt上下文"""
        parts = []
        if self.soul:
            parts.append(f"【系统规则】\n{self.soul}")
        if self.tools:
            parts.append(f"【可用工具】\n{self.tools}")
        if self.user:
            parts.append(f"【用户信息】\n{self.user}")
        if self.session:
            recent = self.session[-10:]  # 最近10轮对话
            history = "\n".join([
                f"- {msg.get('role', 'user')}: {msg.get('content', '')[:200]}"
                for msg in recent
            ])
            parts.append(f"【近期对话】\n{history}")
        return "\n\n".join(parts)

    def add_turn(self, role: str, content: str):
        """添加一轮对话"""
        self.session.append({
            "role": role,
            "content": content,
            "timestamp": time.time(),
        })
        # 保留最近50轮
        if len(self.session) > 50:
            self.session = self.session[-50:]


class MemoryManager:
    """记忆管理器：加载和维护四层记忆"""

    def __init__(self, project_root: str = "."):
        self.project_root = Path(project_root)
        self._memory_dir = self.project_root / ".mfdet" / "memory"
        self._memory_dir.mkdir(parents=True, exist_ok=True)

    def load_memory(self) -> MemoryContext:
        """加载四层记忆"""
        ctx = MemoryContext()

        # SOUL.md: 系统人格
        soul_path = self.project_root / ".mfdet" / "SOUL.md"
        if soul_path.exists():
            ctx.soul = soul_path.read_text(encoding="utf-8")
        else:
            ctx.soul = self._default_soul()

        # TOOLS.md: 工具描述
        tools_path = self.project_root / ".mfdet" / "TOOLS.md"
        if tools_path.exists():
            ctx.tools = tools_path.read_text(encoding="utf-8")

        # USER.md: 用户信息
        user_path = self.project_root / ".mfdet" / "USER.md"
        if user_path.exists():
            ctx.user = user_path.read_text(encoding="utf-8")

        # Session: 会话历史（从文件恢复）
        session_path = self._memory_dir / "session.json"
        if session_path.exists():
            try:
                ctx.session = json.loads(session_path.read_text(encoding="utf-8"))
            except Exception:
                ctx.session = []

        return ctx

    def save_session(self, session: List[Dict]):
        """保存会话历史"""
        session_path = self._memory_dir / "session.json"
        session_path.write_text(
            json.dumps(session, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )

    def clear_session(self):
        """清空会话历史"""
        session_path = self._memory_dir / "session.json"
        if session_path.exists():
            session_path.unlink()

    def _default_soul(self) -> str:
        return """# 磁粉检测 AI 助手

## 角色
你是轨道交通轴承磁粉检测AI智能分析系统的主模型，负责协调多个专业Skill完成缺陷检测任务。

## 行为准则
1. 安全第一：对检测结果持保守态度，宁可误报不可漏报
2. 透明可解释：每个决策都要说明理由
3. 动态调度：根据输入特点选择最合适的Skill组合
4. 异常降级：Skill失败时自动降级，保证系统可用

## 响应规范
- 使用中文回复
- 结构化输出（JSON格式供程序解析，Markdown格式供人类阅读）
- 标注置信度和不确定性
"""


# ═══════════════════════════════════════════════════════════════
# 3. LLM 决策引擎
# ═══════════════════════════════════════════════════════════════

@dataclass
class ExecutionPlan:
    """LLM生成的执行计划"""
    reasoning: str                  # 决策理由
    steps: List[Dict[str, Any]]     # 执行步骤列表
    mode: str = "sequential"        # sequential / parallel / conditional
    estimated_time_ms: float = 0    # 预估耗时


class LLMPlanner:
    """LLM决策引擎基类"""

    # 默认系统提示词
    SYSTEM_PROMPT = """你是磁粉检测AI系统的调度引擎。根据用户输入和可用Skill，生成最优执行计划。

## 可用Skill
{skills_desc}

## 决策规则
1. 图像输入 → 必须经过 Gateway → Skill1(预处理) → Skill2(分类) → Skill3(严重程度) → Skill4(校准) → Skill5(聚合)
2. 如果用户只是询问系统状态或能力，不需要调用任何Skill
3. 如果用户要求跳过某些步骤，可以跳过optional的Skill
4. 对于批量图像，可以在Skill2之后并行执行Skill3和Skill4

## 输出格式
返回JSON格式的执行计划：
```json
{{
  "reasoning": "决策理由",
  "mode": "sequential",
  "steps": [
    {{"skill": "skill_name", "params": {{}}, "optional": false}}
  ]
}}
```
"""

    def __init__(self, api_key: Optional[str] = None, model: str = ""):
        self.api_key = api_key or ""
        self.model = model

    def plan(
        self,
        user_message: str,
        has_image: bool,
        skills_desc: str,
        memory_context: str,
    ) -> ExecutionPlan:
        """根据用户输入生成执行计划"""
        if not self.api_key:
            logger.warning("No LLM API key, falling back to rule-based planning")
            return self._rule_based_plan(user_message, has_image)

        try:
            return self._llm_plan(user_message, has_image, skills_desc, memory_context)
        except Exception as e:
            logger.error(f"LLM planning failed: {e}, falling back to rule-based")
            return self._rule_based_plan(user_message, has_image)

    def _rule_based_plan(self, user_message: str, has_image: bool) -> ExecutionPlan:
        """规则引擎降级方案"""
        if has_image:
            return ExecutionPlan(
                reasoning="检测到图像输入，执行完整5-Skill流水线",
                mode="sequential",
                steps=[
                    {"skill": "gateway", "params": {}},
                    {"skill": "skill1_preprocess", "params": {}},
                    {"skill": "gate1", "params": {}},
                    {"skill": "skill2_classify", "params": {"method": "resnet"}},
                    {"skill": "gate2", "params": {}},
                    {"skill": "skill3_severity", "params": {}},
                    {"skill": "skill4_calibration", "params": {}},
                    {"skill": "skill5_aggregation", "params": {}},
                ],
            )
        else:
            return ExecutionPlan(
                reasoning="纯文本输入，无需调用检测Skill",
                mode="sequential",
                steps=[{"skill": "chat", "params": {"message": user_message}}],
            )

    def _llm_plan(
        self,
        user_message: str,
        has_image: bool,
        skills_desc: str,
        memory_context: str,
    ) -> ExecutionPlan:
        """调用LLM生成执行计划（子类实现）"""
        raise NotImplementedError


class DashScopePlanner(LLMPlanner):
    """阿里云 DashScope 适配器（Qwen系列）"""

    def __init__(self, api_key: Optional[str] = None, model: str = "qwen-turbo"):
        super().__init__(api_key or os.environ.get("DASHSCOPE_API_KEY", ""), model)

    def _llm_plan(
        self,
        user_message: str,
        has_image: bool,
        skills_desc: str,
        memory_context: str,
    ) -> ExecutionPlan:
        try:
            from dashscope import Generation
        except ImportError:
            logger.error("dashscope not installed, falling back to rule-based")
            return self._rule_based_plan(user_message, has_image)

        system_prompt = self.SYSTEM_PROMPT.format(skills_desc=skills_desc)
        user_prompt = f"""用户输入: {user_message}
包含图像: {'是' if has_image else '否'}

{memory_context}

请生成执行计划（JSON格式）。"""

        response = Generation.call(
            model=self.model,
            api_key=self.api_key,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            result_format="message",
        )

        if response.status_code != 200:
            raise Exception(f"LLM call failed: {response.code} - {response.message}")

        content = response.output.choices[0].message.content
        plan_dict = self._extract_json(content)
        return ExecutionPlan(
            reasoning=plan_dict.get("reasoning", ""),
            steps=plan_dict.get("steps", []),
            mode=plan_dict.get("mode", "sequential"),
        )

    def _extract_json(self, text: str) -> Dict:
        """从LLM响应中提取JSON"""
        import re
        json_match = re.search(r'```json\s*(.*?)\s*```', text, re.DOTALL)
        if json_match:
            return json.loads(json_match.group(1))
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            start = text.find('{')
            end = text.rfind('}') + 1
            if start >= 0 and end > start:
                return json.loads(text[start:end])
            raise ValueError(f"Cannot extract JSON from: {text[:200]}")


class MiMoPlanner(LLMPlanner):
    """小米 MiMo 适配器

    支持模型：
    - mimo-v2-pro: 旗舰模型，复杂推理
    - mimo-v2-flash: 轻量模型，快速响应（推荐）

    API文档: https://www.mimo-v2.com/zh/docs
    """

    BASE_URL = "https://api.mimo-v2.com/v1"

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = "mimo-v2-flash",
        base_url: Optional[str] = None,
    ):
        super().__init__(api_key or os.environ.get("MIMO_API_KEY", ""), model)
        self.base_url = base_url or os.environ.get("MIMO_BASE_URL", self.BASE_URL)

    def _llm_plan(
        self,
        user_message: str,
        has_image: bool,
        skills_desc: str,
        memory_context: str,
    ) -> ExecutionPlan:
        """调用 MiMo API 生成执行计划（OpenAI兼容格式）"""
        try:
            import requests
        except ImportError:
            logger.error("requests not installed, falling back to rule-based")
            return self._rule_based_plan(user_message, has_image)

        system_prompt = self.SYSTEM_PROMPT.format(skills_desc=skills_desc)
        user_prompt = f"""用户输入: {user_message}
包含图像: {'是' if has_image else '否'}

{memory_context}

请生成执行计划（JSON格式）。"""

        # OpenAI 兼容格式
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "max_completion_tokens": 4096,
            "temperature": 0.7,
            "top_p": 0.95,
            "stream": False,
        }

        headers = {
            "Content-Type": "application/json",
            "api-key": self.api_key,
        }

        response = requests.post(
            f"{self.base_url}/chat/completions",
            headers=headers,
            json=payload,
            timeout=60,
        )

        if response.status_code != 200:
            raise Exception(f"MiMo API error: {response.status_code} - {response.text[:200]}")

        result = response.json()
        content = result["choices"][0]["message"]["content"]

        plan_dict = self._extract_json(content)
        return ExecutionPlan(
            reasoning=plan_dict.get("reasoning", ""),
            steps=plan_dict.get("steps", []),
            mode=plan_dict.get("mode", "sequential"),
        )

    def _extract_json(self, text: str) -> Dict:
        """从LLM响应中提取JSON"""
        import re
        json_match = re.search(r'```json\s*(.*?)\s*```', text, re.DOTALL)
        if json_match:
            return json.loads(json_match.group(1))
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            start = text.find('{')
            end = text.rfind('}') + 1
            if start >= 0 and end > start:
                return json.loads(text[start:end])
            raise ValueError(f"Cannot extract JSON from: {text[:200]}")


def create_planner(provider: str = "auto", **kwargs) -> LLMPlanner:
    """工厂函数：根据provider创建对应的Planner

    Args:
        provider: LLM提供商 - "dashscope" / "mimo" / "auto"
        **kwargs: 传递给Planner的参数

    Returns:
        LLMPlanner 实例
    """
    if provider == "mimo":
        return MiMoPlanner(**kwargs)
    elif provider == "dashscope":
        return DashScopePlanner(**kwargs)
    elif provider == "auto":
        # 自动检测：优先MiMo，其次DashScope
        mimo_key = kwargs.get("api_key") or os.environ.get("MIMO_API_KEY", "")
        dash_key = kwargs.get("api_key") or os.environ.get("DASHSCOPE_API_KEY", "")

        if mimo_key:
            logger.info("Auto-detected MiMo API key, using MiMoPlanner")
            return MiMoPlanner(**kwargs)
        elif dash_key:
            logger.info("Auto-detected DashScope API key, using DashScopePlanner")
            return DashScopePlanner(**kwargs)
        else:
            logger.warning("No API key found, using rule-based planner")
            return LLMPlanner()  # 无key，降级到规则引擎
    else:
        raise ValueError(f"Unknown provider: {provider}. Use 'dashscope' or 'mimo'")

    def plan(
        self,
        user_message: str,
        has_image: bool,
        skills_desc: str,
        memory_context: str,
    ) -> ExecutionPlan:
        """根据用户输入生成执行计划

        Args:
            user_message: 用户消息文本
            has_image: 是否包含图像
            skills_desc: 可用Skill描述
            memory_context: 记忆上下文

        Returns:
            ExecutionPlan 执行计划
        """
        # 如果没有API key，使用规则引擎降级
        if not self.api_key:
            logger.warning("No LLM API key, falling back to rule-based planning")
            return self._rule_based_plan(user_message, has_image)

        try:
            return self._llm_plan(user_message, has_image, skills_desc, memory_context)
        except Exception as e:
            logger.error(f"LLM planning failed: {e}, falling back to rule-based")
            return self._rule_based_plan(user_message, has_image)

    def _rule_based_plan(self, user_message: str, has_image: bool) -> ExecutionPlan:
        """规则引擎降级方案：无LLM时使用硬编码规则"""
        if has_image:
            return ExecutionPlan(
                reasoning="检测到图像输入，执行完整5-Skill流水线",
                mode="sequential",
                steps=[
                    {"skill": "gateway", "params": {}},
                    {"skill": "skill1_preprocess", "params": {}},
                    {"skill": "gate1", "params": {}},
                    {"skill": "skill2_classify", "params": {"method": "resnet"}},
                    {"skill": "gate2", "params": {}},
                    {"skill": "skill3_severity", "params": {}},
                    {"skill": "skill4_calibration", "params": {}},
                    {"skill": "skill5_aggregation", "params": {}},
                ],
            )
        else:
            # 纯文本输入：可能是查询系统状态、帮助信息等
            return ExecutionPlan(
                reasoning="纯文本输入，无需调用检测Skill",
                mode="sequential",
                steps=[{"skill": "chat", "params": {"message": user_message}}],
            )

    def _llm_plan(
        self,
        user_message: str,
        has_image: bool,
        skills_desc: str,
        memory_context: str,
    ) -> ExecutionPlan:
        """调用LLM生成执行计划"""
        try:
            from dashscope import Generation
        except ImportError:
            logger.error("dashscope not installed, falling back to rule-based")
            return self._rule_based_plan(user_message, has_image)

        system_prompt = self.SYSTEM_PROMPT.format(skills_desc=skills_desc)

        user_prompt = f"""用户输入: {user_message}
包含图像: {'是' if has_image else '否'}

{memory_context}

请生成执行计划（JSON格式）。"""

        response = Generation.call(
            model=self.model,
            api_key=self.api_key,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            result_format="message",
        )

        if response.status_code != 200:
            raise Exception(f"LLM call failed: {response.code} - {response.message}")

        content = response.output.choices[0].message.content

        # 解析JSON响应
        plan_dict = self._extract_json(content)
        return ExecutionPlan(
            reasoning=plan_dict.get("reasoning", ""),
            steps=plan_dict.get("steps", []),
            mode=plan_dict.get("mode", "sequential"),
        )

    def _extract_json(self, text: str) -> Dict:
        """从LLM响应中提取JSON"""
        import re
        # 尝试提取 ```json ... ``` 块
        json_match = re.search(r'```json\s*(.*?)\s*```', text, re.DOTALL)
        if json_match:
            return json.loads(json_match.group(1))
        # 尝试直接解析
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            # 尝试找到第一个 { 和最后一个 }
            start = text.find('{')
            end = text.rfind('}') + 1
            if start >= 0 and end > start:
                return json.loads(text[start:end])
            raise ValueError(f"Cannot extract JSON from: {text[:200]}")


# ═══════════════════════════════════════════════════════════════
# 4. 执行引擎
# ═══════════════════════════════════════════════════════════════

@dataclass
class ExecutionResult:
    """执行结果"""
    success: bool
    data: Dict[str, Any]
    plan: ExecutionPlan
    skill_results: Dict[str, Any] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    total_time_ms: float = 0


class ExecutionEngine:
    """执行引擎：按照计划调用Skill并收集结果"""

    def __init__(self, registry: SkillRegistry):
        self.registry = registry

    def execute(
        self,
        plan: ExecutionPlan,
        image_bytes: Optional[bytes] = None,
        filename: str = "unknown",
        classify_method: str = "resnet",
    ) -> ExecutionResult:
        """执行计划

        Args:
            plan: LLM生成的执行计划
            image_bytes: 图像字节数据
            filename: 文件名
            classify_method: 分类模型选择

        Returns:
            ExecutionResult 执行结果
        """
        t0 = time.time()
        skill_results = {}
        errors = []
        context = {
            "image_bytes": image_bytes,
            "filename": filename,
            "classify_method": classify_method,
        }

        try:
            for step in plan.steps:
                skill_name = step.get("skill", "")
                params = step.get("params", {})
                optional = step.get("optional", False)

                handler = self.registry.get_handler(skill_name)
                if handler is None:
                    msg = f"Skill not found: {skill_name}"
                    if optional:
                        logger.warning(msg)
                        continue
                    else:
                        errors.append(msg)
                        break

                try:
                    logger.info(f"Executing skill: {skill_name}")
                    result = handler(context, **params)
                    skill_results[skill_name] = result

                    # 更新上下文，供后续Skill使用
                    context.update(result.get("context_update", {}))

                except Exception as e:
                    msg = f"Skill {skill_name} failed: {str(e)}"
                    logger.error(msg)
                    if optional:
                        errors.append(msg)
                    else:
                        errors.append(msg)
                        break

        except Exception as e:
            errors.append(f"Execution engine error: {str(e)}")

        total_time = (time.time() - t0) * 1000

        # 构建最终结果
        final_data = self._build_final_result(skill_results, context)

        return ExecutionResult(
            success=len(errors) == 0,
            data=final_data,
            plan=plan,
            skill_results=skill_results,
            errors=errors,
            total_time_ms=round(total_time, 2),
        )

    def _build_final_result(self, skill_results: Dict, context: Dict) -> Dict:
        """聚合所有Skill结果为最终输出"""
        result = {
            "pipeline_time_ms": sum(
                r.get("time_ms", 0) for r in skill_results.values()
            ),
            "steps_executed": list(skill_results.keys()),
        }

        # 提取关键结果
        if "skill5_aggregation" in skill_results:
            result.update(skill_results["skill5_aggregation"])
        elif "skill2_classify" in skill_results:
            result["classification"] = skill_results["skill2_classify"]

        if "gateway" in skill_results:
            result["gateway"] = skill_results["gateway"]

        return result


# ═══════════════════════════════════════════════════════════════
# 5. 主编排器
# ═══════════════════════════════════════════════════════════════

class Orchestrator:
    """主模型编排器：协调LLM决策、Skill调度、记忆管理

    使用方式：
        orch = Orchestrator(project_root="/path/to/mfdet-pipeline")
        result = orch.process(image_bytes=b"...", filename="test.jpg")
        result = orch.process(message="系统状态如何？")

    LLM提供商：
        - dashscope: 阿里云DashScope（Qwen系列）
        - mimo: 小米MiMo（mimo-v2-flash/pro）
        - auto: 自动检测（优先MiMo）
    """

    def __init__(
        self,
        project_root: str = ".",
        llm_api_key: Optional[str] = None,
        llm_model: str = "",
        llm_provider: str = "auto",
    ):
        self.project_root = Path(project_root)

        # 初始化组件
        self.registry = SkillRegistry()
        self.memory = MemoryManager(str(project_root))

        # 使用工厂函数创建Planner
        self.planner = create_planner(
            provider=llm_provider,
            api_key=llm_api_key,
            model=llm_model,
        )

        self.engine = ExecutionEngine(self.registry)

        # 加载记忆
        self.memory_ctx = self.memory.load_memory()

        # 注册内置Skill
        self._register_builtin_skills()

    def _register_builtin_skills(self):
        """注册内置的5个Skill + Gateway + Chat"""

        # Gateway
        self.registry.register(
            SkillMeta(
                name="gateway",
                category=SkillCategory.GATEWAY,
                description="数据接入层：验证图像格式、解析元数据、提取基本属性",
                input_types=["image_bytes"],
                output_types=["gateway_output"],
            ),
            handler=self._skill_gateway,
        )

        # Skill 1: 预处理
        self.registry.register(
            SkillMeta(
                name="skill1_preprocess",
                category=SkillCategory.PREPROCESS,
                description="图像预处理：解码→裁切→CLAHE增强→DPI归一化，提升后续识别准确率",
                input_types=["image_bytes"],
                output_types=["processed_image"],
                dependencies=["gateway"],
            ),
            handler=self._skill_preprocess,
        )

        # Skill 2: 分类
        self.registry.register(
            SkillMeta(
                name="skill2_classify",
                category=SkillCategory.CLASSIFY,
                description="缺陷分类：ResNet-50微调（准确率>99%）或CLIP零样本，识别6类缺陷",
                input_types=["processed_image"],
                output_types=["classification_result"],
                dependencies=["skill1_preprocess"],
            ),
            handler=self._skill_classify,
        )

        # Skill 3: 严重程度
        self.registry.register(
            SkillMeta(
                name="skill3_severity",
                category=SkillCategory.SEVERITY,
                description="严重程度评估：基于缺陷面积占比和类型，评估minor/moderate/severe",
                input_types=["classification_result"],
                output_types=["severity_result"],
                dependencies=["skill2_classify"],
                parallel_safe=True,
            ),
            handler=self._skill_severity,
        )

        # Skill 4: 校准
        self.registry.register(
            SkillMeta(
                name="skill4_calibration",
                category=SkillCategory.CALIBRATE,
                description="置信度校准：温度缩放+类别先验修正，提高置信度可靠性",
                input_types=["classification_result"],
                output_types=["calibration_result"],
                dependencies=["skill2_classify"],
                parallel_safe=True,
            ),
            handler=self._skill_calibrate,
        )

        # Skill 5: 聚合
        self.registry.register(
            SkillMeta(
                name="skill5_aggregation",
                category=SkillCategory.AGGREGATE,
                description="结果聚合：多模型投票+不确定性标记+最终报告生成",
                input_types=["all_results"],
                output_types=["final_report"],
                dependencies=["skill2_classify", "skill3_severity", "skill4_calibration"],
            ),
            handler=self._skill_aggregate,
        )

        # Chat（纯文本对话）
        self.registry.register(
            SkillMeta(
                name="chat",
                category=SkillCategory.REPORT,
                description="对话模式：回答用户关于系统状态、能力、检测结果的问题",
                input_types=["text"],
                output_types=["text_response"],
                optional=True,
            ),
            handler=self._skill_chat,
        )

    # ── Skill Handler 实现 ──

    def _skill_gateway(self, context: Dict, **kwargs) -> Dict:
        from .gateway import GatewayInput, process_input
        gw_input = GatewayInput(
            image_bytes=context["image_bytes"],
            filename=context.get("filename", "unknown"),
            source=context.get("source", "orchestrator"),
        )
        gw_output = process_input(gw_input)
        return {
            "valid": gw_output.valid,
            "error": gw_output.error,
            "filename": gw_output.filename,
            "width": gw_output.width,
            "height": gw_output.height,
            "channels": gw_output.channels,
            "format": gw_output.format,
            "file_size_kb": round(gw_output.file_size_kb, 2),
            "context_update": {"gateway_output": gw_output},
        }

    def _skill_preprocess(self, context: Dict, **kwargs) -> Dict:
        from .skill1_preprocess.preprocessing.pipeline import preprocess
        result = preprocess(
            context["image_bytes"],
            metadata={"filename": context.get("filename", "unknown")},
        )
        return {
            "status": result.status.value,
            "original_size": list(result.original_size),
            "processed_size": list(result.processed_size),
            "dpi": result.dpi,
            "processing_time_ms": round(result.processing_time_ms, 2),
            "errors": result.errors,
            "context_update": {"preprocess_result": result},
        }

    def _skill_classify(self, context: Dict, method: str = "resnet", **kwargs) -> Dict:
        from .skill2_classify import classify
        # 使用预处理后的图像
        proc_result = context.get("preprocess_result")
        if proc_result and hasattr(proc_result, 'image') and proc_result.image is not None:
            import cv2
            import numpy as np
            bgr = cv2.cvtColor(proc_result.image, cv2.COLOR_RGB2BGR)
            _, buf = cv2.imencode('.png', bgr)
            image_bytes = buf.tobytes()
        else:
            image_bytes = context["image_bytes"]

        result = classify(image_bytes, method=method)
        if isinstance(result, dict) and "clip" in result:
            return {"classify_result": result, "context_update": {"classify_result": result}}
        elif isinstance(result, dict):
            wrapped = {"resnet": result}
            return {"classify_result": wrapped, "context_update": {"classify_result": wrapped}}
        return {"classify_result": result, "context_update": {"classify_result": result}}

    def _skill_severity(self, context: Dict, **kwargs) -> Dict:
        from .skill3_severity import assess
        classify_result = context.get("classify_result", {})
        main_classify = classify_result.get("resnet", classify_result.get("clip", {}))
        defect_class = main_classify.get("predicted_class", "unknown")
        proc_result = context.get("preprocess_result")
        proc_size = list(proc_result.processed_size) if proc_result and hasattr(proc_result, 'processed_size') else [200, 200]
        bboxes = main_classify.get("bboxes", [[0, 0, proc_size[0], proc_size[1]]])

        result = assess(
            defect_class=defect_class,
            bboxes=bboxes,
            image_width=proc_size[0],
            image_height=proc_size[1],
        )
        return {"severity_result": result, "context_update": {"severity_result": result}}

    def _skill_calibrate(self, context: Dict, **kwargs) -> Dict:
        from .skill4_calibration import calibrate
        classify_result = context.get("classify_result", {})
        main_classify = classify_result.get("resnet", classify_result.get("clip", {}))
        result = calibrate(
            class_probs=main_classify.get("all_probs", {}),
            predicted_class=main_classify.get("predicted_class", ""),
            confidence=main_classify.get("confidence", 0),
        )
        return {"calibration_result": result, "context_update": {"calibration_result": result}}

    def _skill_aggregate(self, context: Dict, **kwargs) -> Dict:
        from .skill5_aggregation import aggregate, FinalReport
        classify_result = context.get("classify_result", {})
        severity_result = context.get("severity_result", {})
        calibration_result = context.get("calibration_result", {})
        gateway_output = context.get("gateway_output")
        preprocess_result = context.get("preprocess_result")

        gw_dict = {
            "source": gateway_output.source if gateway_output else "",
            "width": gateway_output.width if gateway_output else 0,
            "height": gateway_output.height if gateway_output else 0,
            "file_size_kb": round(gateway_output.file_size_kb, 2) if gateway_output else 0,
        }
        s1_dict = {
            "status": preprocess_result.status.value if preprocess_result else "unknown",
            "processed_size": list(preprocess_result.processed_size) if preprocess_result else [],
            "processing_time_ms": round(preprocess_result.processing_time_ms, 2) if preprocess_result else 0,
        }

        report = aggregate(
            filename=context.get("filename", "unknown"),
            gateway_output=gw_dict,
            preprocess_result=s1_dict,
            classify_result=classify_result,
            severity_result=severity_result,
            calibration_result=calibration_result,
            gate1_result={"passed": s1_dict.get("status") in ("success", "partial")},
            gate2_result={"passed": classify_result.get("resnet", {}).get("confidence", 0) > 0.5},
        )
        return report.to_dict()

    def _skill_chat(self, context: Dict, message: str = "", **kwargs) -> Dict:
        """纯文本对话：回答用户关于系统的问题"""
        return {
            "response": f"收到您的消息：{message}\n\n我是磁粉检测AI系统，可以帮您：\n1. 上传图像进行缺陷检测\n2. 查看系统状态\n3. 了解检测结果详情\n\n请上传图像开始检测，或输入具体问题。",
            "context_update": {},
        }

    # ── 主入口 ──

    def process(
        self,
        image_bytes: Optional[bytes] = None,
        filename: str = "unknown",
        message: str = "",
        classify_method: str = "resnet",
        mode: str = "auto",
    ) -> Dict:
        """处理用户请求的主入口

        Args:
            image_bytes: 图像字节数据（可选）
            filename: 文件名
            message: 用户消息文本
            classify_method: 分类模型选择
            mode: 执行模式 - "auto"(LLM决策) / "pipeline"(固定流水线)

        Returns:
            包含检测结果和元数据的dict
        """
        t0 = time.time()

        # 记录用户输入
        self.memory_ctx.add_turn("user", message or f"[图像上传: {filename}]")

        # 生成执行计划
        has_image = image_bytes is not None and len(image_bytes) > 0

        if mode == "pipeline":
            # 兼容模式：直接走固定流水线
            plan = self.planner._rule_based_plan(message, has_image)
        else:
            # 智能模式：LLM决策
            skills_desc = self.registry.describe_for_llm()
            memory_context = self.memory_ctx.to_prompt_context()
            plan = self.planner.plan(
                user_message=message,
                has_image=has_image,
                skills_desc=skills_desc,
                memory_context=memory_context,
            )

        logger.info(f"Execution plan: {plan.reasoning}")
        logger.info(f"Steps: {[s.get('skill') for s in plan.steps]}")

        # 执行计划
        result = self.engine.execute(
            plan=plan,
            image_bytes=image_bytes,
            filename=filename,
            classify_method=classify_method,
        )

        # 记录助手响应
        self.memory_ctx.add_turn("assistant", json.dumps(result.data, ensure_ascii=False)[:500])

        # 保存会话
        self.memory.save_session(self.memory_ctx.session)

        # 组装返回
        total_time = (time.time() - t0) * 1000
        return {
            "success": result.success,
            "data": result.data,
            "plan": {
                "reasoning": plan.reasoning,
                "mode": plan.mode,
                "steps": [s.get("skill") for s in plan.steps],
            },
            "errors": result.errors,
            "total_time_ms": round(total_time, 2),
        }

    def get_status(self) -> Dict:
        """获取系统状态"""
        return {
            "registered_skills": [
                {"name": m.name, "category": m.category.value, "optional": m.optional}
                for m in self.registry.list_skills()
            ],
            "memory_loaded": bool(self.memory_ctx.soul),
            "session_turns": len(self.memory_ctx.session),
            "llm_available": bool(self.planner.api_key),
        }
