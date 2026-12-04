# -*- coding: utf-8 -*-
"""
MiMo-V2.5-TTS 语音合成封装。

接口文档:
https://mimo.mi.com/docs/en-US/quick-start/usage-guide/audio/speech-synthesis-v2.5

要点:
- 端点: https://api.xiaomimimo.com/v1/chat/completions
- 鉴权: api-key 请求头，API Key 从环境变量 API_KEY 读取（Colab Secrets 会自动注入）
- 待合成文本必须放在 assistant 消息中；风格参数以 (风格) 标签形式加在文本开头
- 内置音色通过 audio.voice 指定；声音设计模型把描述放在 user 消息中
"""

import base64
import io
import os
import time

import requests

MIMO_API_URL = "https://api.xiaomimimo.com/v1/chat/completions"
MIMO_TTS_MODEL = "mimo-v2.5-tts"
MIMO_VOICE_DESIGN_MODEL = "mimo-v2.5-tts-voicedesign"
MIMO_VOICE_PREFIX = "mimo:"

# 内置音色（文档 Built-in Voice List）
MIMO_VOICES = {
    "mimo_default": "mimo_default",  # MiMo-默认
    "冰糖": "冰糖",
    "茉莉": "茉莉",
    "苏打": "苏打",
    "白桦": "白桦",
    "Mia": "Mia",
    "Chloe": "Chloe",
    "Milo": "Milo",
    "Dean": "Dean",
    # 声音设计：参数即为声音描述文本
    "voicedesign": "voicedesign",
}


def is_mimo_voice(voice_spec):
    """判断一个音色字符串是否属于 MiMo TTS（支持 'mimo:音色' 与 '音色-参数' 形式）。"""
    if not voice_spec:
        return False
    spec = voice_spec.strip()
    if spec.lower().startswith(MIMO_VOICE_PREFIX):
        return True
    name = spec.split("-", 1)[0].strip()
    return name in MIMO_VOICES


def parse_mimo_voice(voice_spec):
    """解析音色字符串，返回 {'model', 'voice', 'param'}。"""
    spec = (voice_spec or "").strip()
    if spec.lower().startswith(MIMO_VOICE_PREFIX):
        spec = spec[len(MIMO_VOICE_PREFIX):].strip()

    parts = spec.split("-", 1)
    name = parts[0].strip()
    param = parts[1].strip() if len(parts) > 1 else ""
    voice_id = MIMO_VOICES.get(name, name)

    is_design = voice_id == "voicedesign"
    return {
        "model": MIMO_VOICE_DESIGN_MODEL if is_design else MIMO_TTS_MODEL,
        "voice": None if is_design else voice_id,
        "param": param,
    }


def normalize_mimo_voice(voice_spec):
    """把 '音色名-参数' / 别名规范化为统一的 'mimo:音色名-参数' 格式。"""
    parsed = parse_mimo_voice(voice_spec)
    result = MIMO_VOICE_PREFIX + (parsed["voice"] or "voicedesign")
    if parsed["param"]:
        result += "-" + parsed["param"]
    return result


def get_mimo_api_key():
    """从环境变量（Colab Secrets / .env 注入）读取 API_KEY。"""
    return os.environ.get("API_KEY", "").strip()


def synthesize_mimo_tts(text, output_file, voice_spec, api_key=None, max_retries=3, timeout=120):
    """调用 MiMo TTS 合成单段文本，结果保存为 mp3。"""
    key = (api_key if api_key is not None else get_mimo_api_key()).strip()
    if not key:
        raise RuntimeError(
            "未找到 API_KEY：请先在 Colab Secrets（或环境变量 / .env）中配置 API_KEY，"
            "再使用 MiMo TTS 音色。"
        )

    parsed = parse_mimo_voice(voice_spec)
    param = parsed["param"]

    if parsed["model"] == MIMO_VOICE_DESIGN_MODEL:
        # 声音设计：user 消息是声音描述，assistant 消息是待合成文本
        messages = []
        if param:
            messages.append({"role": "user", "content": param})
        messages.append({"role": "assistant", "content": text})
        audio_options = {"format": "wav"}
    else:
        # 内置音色：风格用 (风格) 标签加在待合成文本开头
        content = f"({param}){text}" if param else text
        messages = [{"role": "assistant", "content": content}]
        audio_options = {"format": "wav", "voice": parsed["voice"] or "mimo_default"}

    payload = {
        "model": parsed["model"],
        "messages": messages,
        "audio": audio_options,
    }
    headers = {"api-key": key, "Content-Type": "application/json"}

    last_error = None
    for attempt in range(max_retries):
        try:
            resp = requests.post(MIMO_API_URL, json=payload, headers=headers, timeout=timeout)
            if resp.status_code != 200:
                raise RuntimeError(f"MiMo TTS API 返回 HTTP {resp.status_code}: {resp.text[:500]}")

            result = resp.json()
            audio_b64 = result["choices"][0]["message"]["audio"]["data"]
            audio_bytes = base64.b64decode(audio_b64)

            # 接口返回 wav，转成 mp3 以兼容现有 TTS 流程
            from pydub import AudioSegment
            AudioSegment.from_file(io.BytesIO(audio_bytes), format="wav").export(output_file, format="mp3")
            return
        except Exception as e:
            last_error = e
            if attempt < max_retries - 1:
                delay = 2 ** attempt
                print(f"[MiMo-TTS] 第 {attempt + 1}/{max_retries} 次调用失败: {e}，{delay} 秒后重试...", flush=True)
                time.sleep(delay)

    raise last_error
