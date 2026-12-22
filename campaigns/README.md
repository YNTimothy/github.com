# 宣发项目

每个正式立项项目使用独立目录：

```text
YYYYMMDD_项目编号_项目名称/
```

建议从 [项目配置模板](../templates/campaign.yaml) 开始，至少包含：

- `campaign.yaml`
- 选题卡、脚本和逐镜表
- `claims.csv`、`rights.csv`、`asset-manifest.csv`、`ai-manifest.csv`
- `00_qc/` 中的技术、字幕、声音、画面和发布检查记录
- 每道验收门的 `gate-record` 文件
- 发布卡、各平台版本索引、数据快照、复盘和事故记录

大型媒体不进入 Git。项目目录保存外部路径、版本、授权和哈希，便于审计与恢复。

阶段、状态和验收条件见 [主 SOP v2.0](../短视频宣发SOP_v2.0.md)。
