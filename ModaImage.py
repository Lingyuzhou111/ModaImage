import os
import re
import json
import time
import random
import requests

import plugins
from plugins import *
from bridge.context import ContextType
from bridge.reply import Reply, ReplyType
from common.log import logger


@plugins.register(
    name="ModaImage",
    desire_priority=85,
    hidden=False,
    desc="使用魔搭ModelScope文生图API，根据命令与参数选择不同模型并生成图片。",
    version="1.0.0",
    author="Assistant",
)
class ModaImage(Plugin):
    def __init__(self):
        super().__init__()

        try:
            conf = super().load_config()
            if not conf:
                raise Exception("未找到配置文件，请在plugins/ModaImage/config.json中配置。")

            # 命令前缀
            self.image_commands = conf.get("image_command", ["M画图", "M生成"])  # 触发绘图
            self.print_model_command = conf.get("print_model_command", "M打印模型")
            self.add_model_command = conf.get("add_model_command", "M添加模型")

            # API配置
            self.base_url = conf.get("base_url", "https://api-inference.modelscope.cn/")
            self.full_generate_url = f"{self.base_url}v1/images/generations"
            self.api_key = conf.get("api_key", "")
            if not self.api_key:
                raise Exception("api_key未配置")

            # 模型映射
            self.default_model_id = conf.get("default_model", "Qwen/Qwen-Image")
            self.model_map = conf.get("model_map", {})
            self.config = conf

            # 比例与分辨率
            self.default_ratio = conf.get("default_ratio", "1:1")
            self.qwen_ratios = conf.get("qwen_ratios", {})
            self.normal_ratios = conf.get("normal_ratios", {})

            # 其它默认参数（目前API未必支持，保留占位以便后续扩展）
            self.default_seed = conf.get("default_seed", -1)
            self.default_steps = conf.get("default_steps", 30)
            self.default_guidance = conf.get("default_guidance", 3.5)
            self.default_negative_prompt = conf.get("default_negative_prompt", "")

            # 事件处理
            self.handlers[Event.ON_HANDLE_CONTEXT] = self.on_handle_context

            logger.info("[ModaImage] 初始化成功")
        except Exception as e:
            logger.error(f"[ModaImage] 初始化失败: {e}")
            raise e

    def on_handle_context(self, e_context: EventContext):
        if e_context["context"].type != ContextType.TEXT:
            return

        content = e_context["context"].content
        if not content:
            return

        # 先处理管理命令（打印/添加模型）
        if content.startswith(self.print_model_command):
            self._handle_print_model(e_context)
            return
        elif content.startswith(self.add_model_command):
            self._handle_add_model(e_context)
            return

        # 仅响应绘图命令
        if not content.startswith(tuple(self.image_commands)):
            return

        try:
            # 去除前缀
            used_prefix = None
            for prefix in self.image_commands:
                if content.startswith(prefix):
                    content = content[len(prefix):].strip()
                    used_prefix = prefix
                    break

            # 解析用户输入
            (
                prompt_text,
                selected_model_id,
                ratio_display,
                size_string,
                steps,
                guidance,
                seed,
                negative_prompt,
            ) = self.parse_user_input(content)

            if not prompt_text:
                e_context["reply"] = Reply(ReplyType.TEXT, "请输入需要生成的图片描述")
                e_context.action = EventAction.BREAK_PASS
                return

            # 发送进度提醒
            model_short = self._reverse_lookup_model_key(selected_model_id) or "自定义"
            size_tip = f"，分辨率 {size_string}" if size_string else ""
            progress_message = f"正在使用 {model_short} 模型以 {ratio_display} 比例生成图片{size_tip}，请稍候..."
            e_context["channel"].send(Reply(ReplyType.TEXT, progress_message), e_context["context"])

            # 生成图片
            image_url = self.generate_image(
                prompt=prompt_text,
                model_id=selected_model_id,
                size=size_string,
                steps=steps,
                guidance=guidance,
                seed=seed,
                negative_prompt=negative_prompt,
            )
            if image_url:
                e_context["channel"].send(Reply(ReplyType.IMAGE_URL, image_url), e_context["context"])
                e_context.action = EventAction.BREAK_PASS
                logger.info(f"[ModaImage] 图片生成成功: {image_url}")
            else:
                e_context["reply"] = Reply(ReplyType.ERROR, "生成图片失败。")
                e_context.action = EventAction.BREAK_PASS

        except Exception as e:
            logger.error(f"[ModaImage] 处理消息出错: {e}")
            e_context["reply"] = Reply(ReplyType.ERROR, f"发生错误: {str(e)}")
            e_context.action = EventAction.BREAK_PASS

    def parse_user_input(self, content: str):
        """解析用户输入，提取提示词、目标模型、比例/分辨率与生成参数。

        支持参数：
        - 模型：--{key}（如 --qwen、--krea、--majic、--flux、--kontext、--小红书）
        - 比例：--ar W:H（决定默认分辨率映射）
        - 尺寸：--size WxH（优先于 --ar）
        - 负面提示：--负面提示：内容
        - 步数：--steps N
        - 引导系数：--guidance X 或 --cfg X
        - 种子：--seed N（-1 表示随机）
        """

        # 1) 提取模型
        selected_model_id = self.default_model_id
        selected_model_key = self._detect_model_key(content)
        if selected_model_key:
            selected_model_id = self.model_map.get(selected_model_key, self.default_model_id)
            # 从内容中移除该模型参数
            content = self._remove_model_flag(content, selected_model_key)

        # 2) 尺寸与比例
        explicit_size = self._extract_size(content)
        if explicit_size:
            content = re.sub(r"--size\s+\d+x\d+", "", content, flags=re.IGNORECASE)
        ratio = self._extract_ratio(content)
        if ratio:
            content = re.sub(r"--ar\s+\d+:\d+", "", content)
        else:
            ratio = self.default_ratio

        # 3) 负面提示
        content, negative_prompt = self._extract_and_strip_negative_prompt(content)

        # 4) 步数、引导系数、种子
        steps = self._extract_steps(content)
        if steps is not None:
            content = re.sub(r"--steps\s+\d+", "", content, flags=re.IGNORECASE)
        guidance = self._extract_guidance(content)
        if guidance is not None:
            content = re.sub(r"--guidance\s+[\d.]+", "", content, flags=re.IGNORECASE)
            content = re.sub(r"--cfg\s+[\d.]+", "", content, flags=re.IGNORECASE)
        seed = self._extract_seed(content)
        if seed is not None:
            content = re.sub(r"--seed\s+-?\d+", "", content, flags=re.IGNORECASE)

        # 5) 清理提示词
        prompt_text = re.sub(r"\s+", " ", content).strip()

        # 6) 计算实际分辨率字符串（优先使用 --size，其次由 --ar 决定）
        if explicit_size:
            size_string = explicit_size
        else:
            size_string = self._ratio_to_size_display(ratio, selected_model_id)

        logger.debug(
            f"[ModaImage] 解析: model_key={selected_model_key}, model_id={selected_model_id}, ratio={ratio}, size={size_string}, steps={steps}, guidance={guidance}, seed={seed}, neg={negative_prompt}, prompt={prompt_text}"
        )

        # 默认参数填充
        if steps is None:
            steps = self.default_steps
        if guidance is None:
            guidance = self.default_guidance
        if seed is None:
            seed = self.default_seed

        return (
            prompt_text,
            selected_model_id,
            ratio,
            size_string,
            steps,
            guidance,
            seed,
            negative_prompt,
        )

    def generate_image(self, prompt: str, model_id: str, size: str, steps: int, guidance: float, seed: int, negative_prompt: str) -> str:
        """调用魔搭生成任务并轮询结果，返回图片URL。"""
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "X-ModelScope-Async-Mode": "true",
        }

        payload = {
            "model": model_id,
            "prompt": prompt,
        }

        # 尺寸
        if size and re.match(r"^\d+x\d+$", size):
            payload["size"] = size

        # 步数/引导
        if isinstance(steps, int) and steps > 0:
            payload["steps"] = steps
        if isinstance(guidance, (int, float)) and guidance > 0:
            payload["guidance"] = guidance

        # 负面提示
        if isinstance(negative_prompt, str) and negative_prompt.strip():
            payload["negative_prompt"] = negative_prompt.strip()

        # 种子：-1 表示随机
        final_seed = seed
        if isinstance(seed, int) and seed == -1:
            final_seed = random.randint(0, 2147483647)
        if isinstance(final_seed, int) and final_seed >= 0:
            payload["seed"] = final_seed

        logger.info(f"[ModaImage] 提交任务: model={model_id}")
        logger.debug(f"[ModaImage] 请求体: {payload}")

        try:
            resp = requests.post(self.full_generate_url, headers=headers, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"), timeout=120)
            resp.raise_for_status()
            task_json = resp.json()
            task_id = task_json.get("task_id")
            if not task_id:
                logger.error(f"[ModaImage] 提交任务未返回task_id: {task_json}")
                # 兼容：若提交失败，尝试最小参数重试
                if resp.status_code == 400:
                    minimal_payload = {"model": model_id, "prompt": prompt}
                    logger.warning("[ModaImage] 使用最小参数重试提交...")
                    resp2 = requests.post(self.full_generate_url, headers=headers, data=json.dumps(minimal_payload, ensure_ascii=False).encode("utf-8"), timeout=120)
                    resp2.raise_for_status()
                    task_json = resp2.json()
                    task_id = task_json.get("task_id")
                if not task_id:
                    raise Exception("提交任务失败：未返回task_id")

            logger.info(f"[ModaImage] 任务已提交, task_id={task_id}")
            return self._poll_task(task_id)
        except requests.exceptions.RequestException as e:
            logger.error(f"[ModaImage] 调用生成接口失败: {e}")
            if hasattr(e, "response") and e.response is not None:
                logger.error(f"[ModaImage] 响应状态: {e.response.status_code}, 内容: {e.response.text}")
            raise

    def _poll_task(self, task_id: str, max_wait_seconds: int = 300, interval_seconds: int = 5) -> str:
        """轮询任务状态，返回图片URL。"""
        poll_url = f"{self.base_url}v1/tasks/{task_id}"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "X-ModelScope-Task-Type": "image_generation",
        }

        start_ts = time.time()
        attempt = 0
        while time.time() - start_ts < max_wait_seconds:
            attempt += 1
            try:
                r = requests.get(poll_url, headers=headers, timeout=30)
                r.raise_for_status()
                data = r.json()
                status = data.get("task_status")

                if status == "SUCCEED":
                    images = data.get("output_images", [])
                    if images:
                        image_url = images[0]
                        logger.info("[ModaImage] 任务成功，获得图片URL")
                        logger.info(f"[ModaImage] 图片URL: {image_url}")
                        return image_url
                    logger.error("[ModaImage] 任务成功但未返回图片URL")
                    return None
                if status == "FAILED":
                    logger.error("[ModaImage] 任务失败")
                    return None

                if attempt % 6 == 0:
                    logger.info("[ModaImage] 任务进行中，继续轮询...")

                time.sleep(interval_seconds)
            except requests.exceptions.RequestException as e:
                logger.error(f"[ModaImage] 轮询失败: {e}")
                time.sleep(interval_seconds)
                continue
            except Exception as e:
                logger.error(f"[ModaImage] 轮询处理异常: {e}")
                time.sleep(interval_seconds)
                continue

        logger.error("[ModaImage] 轮询超时")
        return None

    def _detect_model_key(self, content: str) -> str:
        """检测用户是否通过 --{key} 指定了模型；支持中英文键。"""
        # 优先精确匹配配置中的键
        for key in self.model_map.keys():
            # 对中文键做原样搜索；对英文键做大小写不敏感匹配
            pattern = rf"--{re.escape(key)}\b"
            flags = 0 if self._contains_non_ascii(key) else re.IGNORECASE
            if re.search(pattern, content, flags):
                return key
        return None

    def _contains_non_ascii(self, text: str) -> bool:
        """判断字符串是否包含非ASCII字符（用于中文模型键的正则匹配不使用IGNORECASE）。"""
        try:
            text.encode("ascii")
            return False
        except Exception:
            return True

    def _remove_model_flag(self, content: str, key: str) -> str:
        pattern = rf"--{re.escape(key)}\b"
        flags = 0 if self._contains_non_ascii(key) else re.IGNORECASE
        return re.sub(pattern, "", content, flags=flags).strip()

    def _extract_ratio(self, content: str) -> str:
        m = re.search(r"--ar\s+(\d+:\d+)", content)
        return m.group(1) if m else None

    def _extract_and_strip_negative_prompt(self, content: str):
        m = re.search(r"--负面提示：(.+?)(?=\s*--|\s*$)", content)
        if m:
            neg = m.group(1).strip()
            content = re.sub(r"--负面提示：(.+?)(?=\s*--|\s*$)", "", content).strip()
            return content, neg
        return content, self.default_negative_prompt

    def _extract_steps(self, content: str):
        m = re.search(r"--steps\s+(\d+)", content, re.IGNORECASE)
        return int(m.group(1)) if m else None

    def _extract_guidance(self, content: str):
        # 优先解析 --guidance；若无则解析 --cfg
        m1 = re.search(r"--guidance\s+([\d.]+)", content, re.IGNORECASE)
        m2 = re.search(r"--cfg\s+([\d.]+)", content, re.IGNORECASE)
        m = m1 or m2
        return float(m.group(1)) if m else None

    def _extract_seed(self, content: str):
        m = re.search(r"--seed\s+(-?\d+)", content, re.IGNORECASE)
        return int(m.group(1)) if m else None

    def _extract_size(self, content: str):
        m = re.search(r"--size\s+(\d+x\d+)", content, re.IGNORECASE)
        return m.group(1) if m else None

    def _handle_print_model(self, e_context: EventContext):
        try:
            if not isinstance(self.model_map, dict) or not self.model_map:
                text = "当前可用模型列表：\n(空)"
            else:
                lines = ["当前可用模型列表："]
                index = 1
                for k, v in self.model_map.items():
                    lines.append(f"{index}.{k}: {v}")
                    index += 1
                text = "\n".join(lines)
            reply = Reply(ReplyType.TEXT, text)
            e_context["reply"] = reply
            e_context.action = EventAction.BREAK_PASS
        except Exception as e:
            logger.error(f"[ModaImage] 打印模型列表失败: {e}")
            e_context["reply"] = Reply(ReplyType.ERROR, f"打印模型列表失败: {str(e)}")
            e_context.action = EventAction.BREAK_PASS

    def _handle_add_model(self, e_context: EventContext):
        try:
            content = e_context["context"].content
            # 去掉命令前缀
            args = content[len(self.add_model_command):].strip()
            if not args:
                e_context["reply"] = Reply(ReplyType.TEXT, "格式错误：请使用 ‘%s 名称：模型ID’" % self.add_model_command)
                e_context.action = EventAction.BREAK_PASS
                return
            # 支持中文冒号与英文冒号
            delims = ['：', ':']
            key = None
            value = None
            for d in delims:
                if d in args:
                    parts = args.split(d, 1)
                    key = parts[0].strip()
                    value = parts[1].strip()
                    break
            if not key or not value:
                e_context["reply"] = Reply(ReplyType.TEXT, "格式错误：请使用 ‘%s 名称：模型ID’" % self.add_model_command)
                e_context.action = EventAction.BREAK_PASS
                return
            # 更新内存映射
            if not isinstance(self.model_map, dict):
                self.model_map = {}
            self.model_map[key] = value
            # 保存到配置
            if not isinstance(self.config, dict):
                self.config = {}
            self.config["model_map"] = self.model_map
            super().save_config(self.config)
            logger.info(f"[ModaImage] 已添加/更新模型: {key} -> {value}")
            msg = f"添加模型成功！使用「{self.print_model_command}」可查看最新模型列表"
            e_context["reply"] = Reply(ReplyType.TEXT, msg)
            e_context.action = EventAction.BREAK_PASS
        except Exception as e:
            logger.error(f"[ModaImage] 添加模型失败: {e}")
            e_context["reply"] = Reply(ReplyType.ERROR, f"添加模型失败: {str(e)}")
            e_context.action = EventAction.BREAK_PASS

    def _ratio_to_size_display(self, ratio: str, model_id: str) -> str:
        ratio_map = self.qwen_ratios if self._is_qwen_model(model_id) else self.normal_ratios
        if ratio in ratio_map:
            size = ratio_map[ratio]
            return f"{size.get('width', '')}x{size.get('height', '')}"
        # 兜底
        default_map = self.qwen_ratios if self._is_qwen_model(model_id) else self.normal_ratios
        default_size = default_map.get(self.default_ratio, {})
        return f"{default_size.get('width', '')}x{default_size.get('height', '')}"

    def _is_qwen_model(self, model_id: str) -> bool:
        return str(model_id).lower().startswith("qwen/")

    def _reverse_lookup_model_key(self, model_id: str) -> str:
        for k, v in self.model_map.items():
            if v == model_id:
                return k
        return None

    def get_help_text(self, **kwargs):
        lines = []
        lines.append("Moda Image 插件使用指南：")
        lines.append(f"1. 使用 {', '.join(self.image_commands)} 作为绘图命令前缀")
        lines.append("2. 使用 '--ar' 指定比例，如：--ar 16:9；或 '--size WxH' 指定分辨率")
        lines.append("3. 使用 '--qwen'、'--krea'、'--majic'、'--flux'、'--kontext'、'--小红书' 指定模型")
        lines.append("4. 可选生成参数：--负面提示：内容、--steps N、--guidance X 或 --cfg X、--seed N(-1为随机)")
        lines.append("示例：M画图 一只可爱的小猫")
        lines.append("示例：M画图 一幅水墨山水画 --qwen --ar 16:9")
        lines.append("示例：M画图 一个机甲战士 --krea --ar 9:16")
        lines.append("示例：M生成 一个汉服美女 --majic --ar 1:1")
        lines.append("示例：M生成 一个女孩在星巴克喝咖啡 --ar 3:4 --小红书")
        return "\n".join(lines)