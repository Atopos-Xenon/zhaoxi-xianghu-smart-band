# 基于语音呼救、异常识别与家社联动的低成本智能手环

## English

A low-cost smart bracelet for elderly home care. Based on ESP32-S3, it supports heart-rate monitoring, fall detection, voice SOS, and audio-vibration alerts. Cloud services and a WeChat Mini Program let families view health data and receive alerts, while communities can monitor users. Functional prototype; data is not for medical diagnosis.

## 项目内容

- `ZhaoXi_Bracelet.ino`: ESP32-S3 手环固件
- `miniprogram/`: 微信小程序源码
- `dashboard/`: Flask 数据看板与设备数据服务
- `PCB工程文件.epro`: PCB 工程文件
- `项目研究报告.docx`: 项目研究报告

## 开始使用

1. 在 `dashboard/` 安装 `requirements.txt` 中的 Python 依赖并启动服务。
2. 在固件中配置 Wi-Fi、服务器地址和设备令牌，再烧录到 ESP32-S3。
3. 使用微信开发者工具打开 `miniprogram/`，将 API 地址和 MQTT 地址替换为实际服务地址。

## 安全说明

请勿将 Wi-Fi 密码、百度密钥、DeepSeek API Key、MQTT 凭据等真实密钥提交到仓库。心率数据仅供参考，不用于医疗诊断。
