#!/usr/bin/env python3
"""llm_client.py - DeepSeek LLM client for simulation plan generation.

Implements the LLMClient interface using DeepSeek API (OpenAI-compatible).
Reads configuration from .env file or environment variables.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, Optional

# Load .env from project root
_PROJECT_ROOT = Path(__file__).resolve().parents[3]
try:
    from dotenv import load_dotenv
    load_dotenv(_PROJECT_ROOT / ".env")
except ImportError:
    pass

from openai import OpenAI


# System prompt for simulation plan generation
_SYSTEM_PROMPT = """你是一个电磁腔体仿真编排器的 AI 助手。用户会用自然语言描述他们想要的仿真任务，你需要将其转换为结构化的执行计划。

你需要输出 JSON 格式的执行计划，包含以下信息：
1. name: 运行标识符（英文，如 box_te101）
2. steps: 有序的 skill 执行步骤列表

支持的 skill 及其参数：
- geo: 几何体生成
  - type: "box" (矩形腔体, 需要 w/h/d 单位米), "cylinder" (圆柱腔体, 需要 r/h 单位米), "step" (STEP 导入, 需要 step_path)
- mesh: 网格生成
  - nx, ny, nz: 网格分辨率 (整数, 默认每方向 5)
  - use_gmsh: 是否使用 Gmsh (bool, 默认 true)
- material: 材料设定 (默认真空+PEC壁面, 通常无需额外参数)
- discretize: 有限元离散化 (自动从上游获取网格和材料)
- solve: 特征值求解
  - n_modes: 求解模式数 (整数, 默认 6)
- post: 后处理 (自动从上游获取模式数据)
- verify: 验证
  - benchmark: 包含 name, mode, a, b, d, c (光速) 等验证参数
  - tol_pct: 容差百分比 (默认 0.1)
- visualize: 交互可视化 (在 verify 之后执行)
  - backend: "plotly" (默认，生成 HTML) 或 "pyvista" (高级分析 PNG)
  - operation: "preview" (默认)

标准 DAG 执行顺序: geo → mesh → material → discretize → solve → post → verify → visualize

注意:
- 所有尺寸必须转为米 (m): 1cm=0.01m, 1mm=0.001m
- 如果用户没指定网格分辨率，根据腔体尺寸和精度需求推荐合理值
- 如果用户没指定模式数，默认 6
- verify 的 benchmark 应根据几何类型自动设定
- 最后总是加一个 visualize 步骤，用于生成交互可视化

只输出 JSON，不要其他文字。"""


class DeepSeekClient:
    """DeepSeek LLM client for plan generation.

    Reads API key and configuration from environment variables:
    - DEEPSEEK_API_KEY: API authentication key
    - DEEPSEEK_BASE_URL: API endpoint (default https://api.deepseek.com)
    - DEEPSEEK_MODEL: Model name (default deepseek-chat)
    """

    def __init__(self, timeout_s: float = 30.0):
        self.timeout_s = timeout_s
        self.api_key = os.environ.get("DEEPSEEK_API_KEY", "")
        self.base_url = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
        self.model = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")

        if not self.api_key:
            raise ConnectionError(
                "DEEPSEEK_API_KEY not set. Please configure it in .env file."
            )

        self.client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            timeout=self.timeout_s,
        )

    def generate_plan(self, user_description: str) -> Dict[str, Any]:
        """Call DeepSeek to generate an execution plan from natural language.

        Args:
            user_description: User's simulation request (max 2000 chars).

        Returns:
            Dict with "name" and "steps" fields.

        Raises:
            TimeoutError: If API doesn't respond within timeout.
            ConnectionError: If API is unreachable.
        """
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {"role": "user", "content": user_description},
                ],
                temperature=0.1,
                max_tokens=2000,
                response_format={"type": "json_object"},
            )
        except Exception as e:
            error_str = str(e).lower()
            if "timeout" in error_str:
                raise TimeoutError(f"DeepSeek API timeout: {e}")
            raise ConnectionError(f"DeepSeek API error: {e}")

        # Parse response
        content = response.choices[0].message.content
        if not content:
            raise ConnectionError("DeepSeek returned empty response")

        try:
            plan = json.loads(content)
        except json.JSONDecodeError as e:
            # Try to extract JSON from markdown code blocks
            import re
            match = re.search(r"```(?:json)?\s*(.*?)\s*```", content, re.DOTALL)
            if match:
                plan = json.loads(match.group(1))
            else:
                raise ConnectionError(f"DeepSeek returned non-JSON response: {content[:200]}")

        return plan

    def refine_plan(
        self, user_feedback: str, current_plan: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Regenerate plan incorporating user feedback.

        Args:
            user_feedback: User's modification request.
            current_plan: The current execution plan.

        Returns:
            Updated plan dict.
        """
        prompt = (
            f"当前执行计划:\n```json\n{json.dumps(current_plan, indent=2, ensure_ascii=False)}\n```\n\n"
            f"用户修改意见: {user_feedback}\n\n"
            f"请根据用户意见修改执行计划，输出修改后的完整 JSON。"
        )

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.1,
                max_tokens=2000,
                response_format={"type": "json_object"},
            )
        except Exception as e:
            # On failure, return original plan
            return current_plan

        content = response.choices[0].message.content
        if not content:
            return current_plan

        try:
            return json.loads(content)
        except json.JSONDecodeError:
            import re
            match = re.search(r"```(?:json)?\s*(.*?)\s*```", content, re.DOTALL)
            if match:
                return json.loads(match.group(1))
            return current_plan
