# ModaImage 插件

ModaImage是一个适用于dow-859-ipad项目的画图插件，调用魔搭ModelScope文生图API进行图片生成，支持多种模型、参数配置和动态模型管理。

> dow-859-ipad项目链接: https://github.com/Lingyuzhou111/dow-ipad-859

> 获取API密钥: 访问 [魔搭ModelScope](https://www.modelscope.cn/) 获取API密钥

## 功能特性

- 🎨 **文生图功能**：支持多种魔搭平台模型，包括Qwen、FLUX、Majic等系列
- 📐 **灵活尺寸控制**：支持比例指定(--ar)和精确尺寸(--size)两种方式
- ⚙️ **丰富生成参数**：支持步数、引导系数、种子、负面提示等参数
- 🔄 **动态模型管理**：支持运行时添加新模型，无需重启插件
- 📋 **模型列表查看**：可随时查看当前可用的所有模型
- ⚡ **异步处理**：使用魔搭异步API，支持长时间任务轮询

## 配置说明

### config.json 配置

```json
{
  "image_command": ["M画图", "M生成"],
  "print_model_command": "M打印模型",
  "add_model_command": "M添加模型",
  "base_url": "https://api-inference.modelscope.cn/",
  "api_key": "your_api_key_here",
  "default_model": "Qwen/Qwen-Image",
  "model_map": {
    "qwen": "Qwen/Qwen-Image",
    "flux": "MusePublic/489_ckpt_FLUX_1",
    "majic": "MAILAND/majicflus_v1",
    "krea": "black-forest-labs/FLUX.1-Krea-dev",
    "kontext": "MusePublic/FLUX.1-Kontext-Dev",
    "小红书": "yiwanji/FLUX_xiao_hong_shu_ji_zhi_zhen_shi_V2"
  },
  "default_seed": -1,
  "default_steps": 30,
  "default_guidance": 3.5,
  "default_negative_prompt": "lowres, bad anatomy, bad hands, text, error, missing fingers, extra digit, fewer digits, cropped, worst quality, low quality, normal quality, jpeg artifacts, signature, watermark, username, blurry",
  "default_ratio": "1:1",
  "qwen_ratios": {
    "1:1": {"width": 1328, "height": 1328},
    "3:4": {"width": 1104, "height": 1472},
    "4:3": {"width": 1472, "height": 1104},
    "9:16": {"width": 928, "height": 1664},
    "16:9": {"width": 1664, "height": 928}
  },
  "normal_ratios": {
    "1:1": {"width": 1024, "height": 1024},
    "3:4": {"width": 864, "height": 1152},
    "4:3": {"width": 1152, "height": 864},
    "9:16": {"width": 768, "height": 1344},
    "16:9": {"width": 1344, "height": 768}
  }
}
```

### 配置参数说明

- `image_command`: 绘图命令前缀
- `print_model_command`: 打印模型列表命令
- `add_model_command`: 添加新模型命令
- `base_url`: 魔搭API基础地址
- `api_key`: 魔搭API密钥
- `default_model`: 默认使用的模型
- `model_map`: 模型名称到模型ID的映射
- `default_seed`: 默认种子值(-1表示随机)
- `default_steps`: 默认推理步数
- `default_guidance`: 默认引导系数
- `default_negative_prompt`: 默认负面提示词
- `qwen_ratios`: Qwen系列模型支持的比例配置
- `normal_ratios`: 其他模型支持的比例配置

## 使用方法

### 基础绘图命令

```
M画图 一只可爱的小猫
M生成 一张酷炫的电影海报
```

### 指定模型和比例

```
M画图 一幅水墨山水画 --qwen --ar 16:9
M画图 一个机甲战士 --krea --ar 9:16
M生成 一个汉服美女 --majic --ar 1:1
M生成 一个女孩在星巴克喝咖啡 --ar 3:4 --小红书
```

### 指定精确尺寸

```
M画图 一张海报 --size 1024x1280
M生成 一张头像 --size 512x512
```

### 高级生成参数

```
M画图 一个女孩 --qwen --ar 9:16 --steps 35 --guidance 5.5 --seed 1234
M生成 一张照片 --majic --size 1024x1280 --负面提示：模糊，低质量
```

### 模型管理命令

```
M打印模型                    # 查看当前可用模型列表
M添加模型 麦橘美人：merjic/majicbeauty-qwen1    # 添加新模型
```

## 支持的模型

### 预设模型
- `qwen`: Qwen/Qwen-Image - 通义千问图像模型
- `flux`: MusePublic/489_ckpt_FLUX_1 - FLUX基础模型
- `majic`: MAILAND/majicflus_v1 - 麦橘超然模型
- `krea`: black-forest-labs/FLUX.1-Krea-dev - FLUX Krea模型
- `kontext`: MusePublic/FLUX.1-Kontext-Dev - FLUX Kontext模型
- `小红书`: yiwanji/FLUX_xiao_hong_shu_ji_zhi_zhen_shi_V2 - 小红书风格模型

### 自定义模型
支持通过 `M添加模型` 命令动态添加任意魔搭平台模型

## 功能特点

### 1. 智能比例映射
- 根据选择的模型自动选择合适的分辨率配置
- Qwen模型使用 `qwen_ratios` 配置
- 其他模型使用 `normal_ratios` 配置
- 支持 `--ar` 比例和 `--size` 精确尺寸两种方式

### 2. 丰富生成参数
- **步数控制**: `--steps N` 控制推理步数，影响生成质量和速度
- **引导系数**: `--guidance X` 或 `--cfg X` 控制生成图像的创造性
- **种子控制**: `--seed N` 控制生成结果的随机性，-1表示随机
- **负面提示**: `--负面提示：内容` 指定不希望出现的元素

### 3. 动态模型管理
- 运行时添加新模型，无需重启插件
- 支持中文和英文模型名称
- 模型配置实时保存到config.json
- 支持模型名称的覆写更新

### 4. 异步任务处理
- 使用魔搭异步API提交任务
- 自动轮询任务状态
- 支持长时间任务等待
- 完善的错误处理和重试机制

## 参数详解

### 尺寸参数
- `--ar W:H`: 指定宽高比例，如 `--ar 16:9`
- `--size WxH`: 指定精确像素尺寸，如 `--size 1024x1280`

### 生成参数
- `--steps N`: 推理步数，范围建议20-50，默认30
- `--guidance X`: 引导系数，范围建议1.0-20.0，默认3.5
- `--cfg X`: 引导系数简写，与--guidance功能相同
- `--seed N`: 随机种子，-1表示随机，其他值保证结果可重现

### 模型参数
- `--{模型名}`: 指定使用的模型，如 `--qwen`、`--majic`、`--小红书`

## 错误处理

插件包含完善的错误处理机制：

- API请求失败自动重试
- 任务轮询超时处理
- 参数验证和错误提示
- 网络异常自动重试
- 详细的错误日志记录

## 日志记录

插件提供详细的日志记录：

- 用户操作日志
- API调用日志
- 任务状态日志
- 错误信息日志
- 模型管理操作日志

## 注意事项

1. **API密钥配置**: 确保在config.json中配置正确的魔搭API密钥
2. **模型可用性**: 添加自定义模型前请确认模型在魔搭平台可用
3. **参数范围**: 某些参数有合理范围限制，超出范围可能导致生成失败
4. **网络稳定性**: 长时间任务需要稳定的网络连接
5. **存储空间**: 生成的图片会占用临时存储空间

## 使用建议

1. **提示词优化**: 使用详细、具体的描述词获得更好的生成效果
2. **参数调优**: 根据需求调整steps和guidance参数平衡质量和速度
3. **模型选择**: 不同模型适合不同风格，建议多尝试找到最适合的
4. **批量生成**: 使用相同seed可以生成风格一致的不同图片

## 更新日志

### v1.0.0
- 初始版本发布
- 支持基础文生图功能
- 支持多种魔搭平台模型
- 支持动态模型管理
- 支持丰富的生成参数
- 支持智能比例映射
- 支持异步任务处理

## 技术支持

如遇到问题，请检查：
1. API密钥是否正确配置
2. 网络连接是否正常
3. 模型名称是否正确
4. 参数格式是否符合要求

更多信息请参考魔搭ModelScope官方文档。
