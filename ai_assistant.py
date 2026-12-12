# ai_assistant.py — AI 助手(情景摘要 + 对话查询)
# 独立模块:未配置/调用失败只影响 AI 页签,不触碰主看板逻辑。
# 配置(不进代码): st.secrets["ai"] = {api_key, base_url, model}
# 本地 .streamlit/secrets.toml;云端 Secrets 面板。默认 DeepSeek(OpenAI 兼容)。
import json
import re

import streamlit as st

DEFAULT_BASE_URL = "https://api.deepseek.com"
DEFAULT_MODEL = "deepseek-chat"

RISK_LABELS = {"en": {"Low": "Low", "Medium": "Medium", "High": "High", "Undetermined": "Undetermined"},
               "zh": {"Low": "低", "Medium": "中", "High": "高", "Undetermined": "待确定"}}


def ai_config():
    try:
        cfg = dict(st.secrets["ai"])
    except Exception:
        return None
    if not cfg.get("api_key"):
        return None
    return cfg


def _client(cfg):
    from openai import OpenAI
    return OpenAI(api_key=cfg["api_key"],
                  base_url=cfg.get("base_url", DEFAULT_BASE_URL))


def _model(cfg):
    return cfg.get("model", DEFAULT_MODEL)


def results_context(intervention, baseline, lang="en"):
    """把当前情景结果压成一段紧凑文本,供 LLM 阅读。"""
    risk = RISK_LABELS[lang]
    def fmt(v, digits=3):
        return f"{v:.{digits}f}" if pd_notna(v) else "-"

    def counts(df):
        c = df["Risk_Level"].value_counts()
        return ", ".join(f"{risk.get(k, k)} {int(c.get(k, 0))}" for k in ["High", "Medium", "Low", "Undetermined"])

    lines = []
    if lang == "zh":
        lines.append("当前情景：")
        lines.append(f"- 干预：雨强 {intervention['Rainfall_i'].iloc[0]:.0f} mm/h、排水开 {intervention['Inlet_Open_Ratio'].iloc[0]:.0%}、"
                     f"挡板 {intervention['Barrier_Height_m'].iloc[0]*1000:.0f} mm、C_eff={intervention['Runoff_C'].iloc[0]:.2f}、n={intervention['Manning_n'].iloc[0]}")
        lines.append(f"- 基线：雨强 {baseline['Rainfall_i'].iloc[0]:.0f} mm/h、排水开 {baseline['Inlet_Open_Ratio'].iloc[0]:.0%}、挡板 {baseline['Barrier_Height_m'].iloc[0]*1000:.0f} mm")
        lines.append(f"- 干预风险分布（53 扇外门）：{counts(intervention)}；基线：{counts(baseline)}")
        top = intervention.sort_values("Water_Depth_h", ascending=False).head(8)
        lines.append("- 积水最深的 8 扇门（编号 / 水深 h m / 门槛 Δz m / 风险）：")
        for _, r in top.iterrows():
            lines.append(f"  {r['Entrance_ID']} / {r['Water_Depth_h']:.3f} / {r['Delta_z'] if pd_notna(r['Delta_z']) else '-'} / {risk.get(r['Risk_Level'], r['Risk_Level'])}")
    else:
        lines.append("Current scenario:")
        lines.append(f"- Intervention: rainfall {intervention['Rainfall_i'].iloc[0]:.0f} mm/h, drain open {intervention['Inlet_Open_Ratio'].iloc[0]:.0%}, "
                     f"barrier {intervention['Barrier_Height_m'].iloc[0]*1000:.0f} mm, C_eff={intervention['Runoff_C'].iloc[0]:.2f}, n={intervention['Manning_n'].iloc[0]}")
        lines.append(f"- Baseline: rainfall {baseline['Rainfall_i'].iloc[0]:.0f} mm/h, drain open {baseline['Inlet_Open_Ratio'].iloc[0]:.0%}, "
                     f"barrier {baseline['Barrier_Height_m'].iloc[0]*1000:.0f} mm")
        lines.append(f"- Intervention risk counts (53 exterior entrances): {counts(intervention)}; baseline: {counts(baseline)}")
        top = intervention.sort_values("Water_Depth_h", ascending=False).head(8)
        lines.append("- Eight entrances with the largest ponding depth (ID / depth h m / threshold Δz m / risk):")
        for _, r in top.iterrows():
            lines.append(f"  {r['Entrance_ID']} / {r['Water_Depth_h']:.3f} / {r['Delta_z'] if pd_notna(r['Delta_z']) else '-'} / {risk.get(r['Risk_Level'], r['Risk_Level'])}")
    return "\n".join(lines)


def _chat(cfg, system, user, temperature=0.3):
    client = _client(cfg)
    response = client.chat.completions.create(
        model=_model(cfg), temperature=temperature,
        messages=[{"role": "system", "content": system},
                  {"role": "user", "content": user}],
    )
    return response.choices[0].message.content.strip()


def summarize_scenario(intervention, baseline, lang="en"):
    """一键情景摘要。返回 (ok, text)。"""
    cfg = ai_config()
    if cfg is None:
        return False, "AI_NOT_CONFIGURED"
    system = {
        "zh": "你是港科大校园洪水筛查数字孪生看板的分析助手。根据给定数据写一段 3-5 句的中文总结："
              "情景设置、风险概览、最需要关注的入口、运营建议。只依据给定数据，不要编造数字；语气专业、简洁。",
        "en": "You are the analysis assistant of the HKUST campus flood screening digital-twin dashboard. "
              "Write a 3-5 sentence summary in English from the given data: scenario settings, risk overview, "
              "the entrances that need attention most, and operational recommendations. "
              "Use only the given numbers; do not invent data. Be professional and concise.",
    }[lang]
    try:
        text = _chat(cfg, system, results_context(intervention, baseline, lang))
        return True, text
    except Exception as error:
        return False, str(error)


def parse_intent(user_text, lang="en"):
    """把用户自然语言解析成结构化意图。失败返回 None。"""
    cfg = ai_config()
    if cfg is None:
        return None
    system = {
        "zh": "你是洪水看板的情景控制解析器。把用户请求解析为 JSON，只输出 JSON，字段："
              'rain(干预雨强 mm/h，0-200 或 null)、drain(排水开度 0-1 小数或 null)、'
              'barrier(挡板高度 mm，0-600 或 null)、'
              'question(关于看板结果的提问；若用户只是下达情景指令则为空字符串)、'
              'action("set_scenario"=需要修改情景参数；"ask_only"=只问结果；"other"=与看板无关)。'
              '模糊指令：如"雨大一点"→150、"排水堵死/全堵"→0、"排水正常"→1。',
        "en": "You are the scenario-control parser of a flood dashboard. Parse the user request into JSON. "
              "Output JSON only, with fields: "
              "rain (intervention rainfall mm/h, 0-200 or null), drain (inlet open ratio 0-1 or null), "
              "barrier (barrier height mm, 0-600 or null), "
              "question (a question about dashboard results; empty string if the user only sets the scenario), "
              "action (\"set_scenario\" if scenario parameters change, \"ask_only\" if only asking about results, "
              "\"other\" if unrelated to the dashboard). "
              "Vague commands: \"heavier rain\" → 150; \"block the drains\" → 0; \"drains normal\" → 1.",
    }[lang]
    try:
        raw = _chat(cfg, system, user_text, temperature=0)
        match = re.search(r"\{.*\}", raw, flags=re.S)
        if not match:
            return None
        intent = json.loads(match.group(0))
        return intent
    except Exception:
        return None


def answer_question(question, intervention, baseline, lang="en"):
    """基于当前看板数据回答问题。返回 (ok, text)。"""
    cfg = ai_config()
    if cfg is None:
        return False, "AI_NOT_CONFIGURED"
    system = {
        "zh": "你是港科大校园洪水筛查数字孪生看板的助手。根据给定数据用中文回答问题。"
              "数据不足以回答时直接说明。不要编造数据。回答控制在 150 字内。",
        "en": "You are the assistant of the HKUST campus flood screening digital-twin dashboard. "
              "Answer the question in English using the given data. If the data is insufficient, say so. "
              "Do not invent numbers. Keep the answer within 120 words.",
    }[lang]
    user = results_context(intervention, baseline, lang) + "\n\nQuestion: " + question
    try:
        text = _chat(cfg, system, user)
        return True, text
    except Exception as error:
        return False, str(error)


def apply_intent(intent):
    """把解析出的参数写进干预情景滑杆的 session_state,返回变化描述列表。"""
    changes = []
    rain = intent.get("rain")
    if isinstance(rain, (int, float)) and 0 <= rain <= 200:
        st.session_state["intervention_rainfall_mm_h"] = float(rain)
        changes.append(f"{rain:.0f} mm/h")
    drain = intent.get("drain")
    if isinstance(drain, (int, float)) and 0 <= drain <= 1:
        st.session_state["intervention_drainage_open"] = float(drain)
        changes.append(f"drain {drain:.0%}")
    barrier = intent.get("barrier")
    if isinstance(barrier, (int, float)) and 0 <= barrier <= 600:
        st.session_state["barrier_mm"] = float(barrier)
        changes.append(f"barrier {barrier:.0f} mm")
    return changes


def pd_notna(value):
    try:
        import pandas as pd
        return pd.notna(value)
    except Exception:
        return value is not None
