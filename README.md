# 短视频宣发工作流仓库

本仓库是短视频宣发 SOP、模板、配置和自动检查的唯一事实源。当前正式基线为 **SOP v2.0**。

主入口：

- [短视频宣发全流程 SOP v2.0](./短视频宣发SOP_v2.0.md)
- [发布事故处置手册](./docs/incident-runbook.md)
- [协作与变更规则](./CONTRIBUTING.md)
- [版本记录](./CHANGELOG.md)

## 工作流

```text
战略与产能基线
  → 选题雷达与采集
  → 证据、风险和综合研判
  → G1 选题签发
  → G2 脚本锁定
  → G3 制作锁定
  → 剪映装配与剪辑
  → G4 画面锁定
  → G5 发布放行
  → 渠道发布与舆情观察
  → 数据复盘与规则校准
```

不同时效的选题使用两条通道：

- **Fast Lane：**P0 紧急热点，压缩交付形式，但不跳过事实、权利和发布放行。
- **Standard Lane：**P1—P3，执行完整的脚本、分镜、制作和评审流程。

## 目录

| 路径 | 用途 |
|---|---|
| `短视频宣发SOP_v2.0.md` | 当前正式主文件，规定阶段、状态、验收门和责任 |
| `config/` | 账号、内容配比、评分、工具边界、数据治理和平台规则配置 |
| `templates/` | 选题卡、脚本、分镜、权利、AI 记录、发布卡和事故报告模板 |
| `schemas/` | 机器可校验的数据结构 |
| `checklists/` | G0—G5 可执行验收表 |
| `radar/` | 信息源登记、监测词库及将来的标准化采集产物 |
| `campaigns/` | 具体项目链接、文本记录和索引；大型媒体存放在受控素材库 |
| `shared/` | 品牌资料、平台规则和跨项目资料 |
| `skills/` | 已实现、可验证并纳入版本管理的两个 Codex Skills |
| `docs/` | 专项运行手册 |
| `scripts/` | 仓库校验和数据校验脚本 |
| `tests/` | Skill 脚本的行为测试 |
| `.github/` | Issue 表单、PR 模板和 CI |

## 开始一个项目

1. 在 [账号配置示例](./config/accounts.example.yaml) 和 [平台规则示例](./config/platform-rules.example.yaml) 的基础上建立实际配置，不要提交账号凭据。
2. 由雷达运营维护 [信息源登记](./radar/sources.yaml) 和 [监测词库](./radar/topic-ontology.yaml)。
3. 从 [项目配置模板](./templates/campaign.yaml) 和 [选题卡模板](./templates/topic-card.md) 开始。
4. 按 [G1 检查表](./checklists/G1-topic.md) 签发选题，再进入脚本和制作。
5. 使用 [验收记录模板](./templates/gate-record.yaml) 记录每一个放行决定。
6. 发布后执行数据复盘，根据真实表现调整评分配置和流程。

## 仓库边界

Git 保存可控的文本资产和审计记录，不是视频素材盘。不得提交：

- 视频、音频、图片、剪映工程和设计源文件；
- 密码、Cookie、令牌、私钥和账号恢复信息；
- 未脱敏的客户隐私、合同、预算和内部商业材料。

大型素材在外部系统保存，仓库中保留路径、授权状态、版本和哈希。

## 修改与验证

所有实质修改遵循 Issue → 分支 → PR → 自动检查 → 合并 → Release 的流程，详见 [CONTRIBUTING.md](./CONTRIBUTING.md)。

本地验证：

```powershell
python -m pip install -r requirements-dev.txt
python scripts/validate_repo.py
```

GitHub Actions 会在 PR、主分支更新和每周定时运行相同检查。

## 已实现的 Skills

- [topic-radar](./skills/topic-radar/SKILL.md)：校验并去重信号，按配置评分，输出选题卡、候选表和雷达报告。
- [release-gate](./skills/release-gate/SKILL.md)：核对 G1—G4、主张、权利、AI 记录、字幕和媒体规格，生成 G5 `HOLD` 证据报告。

`storyboard-pack`、`jianying-handoff`、`video-script`、`analytics-review` 目前仍是流程接口，尚未作为可执行 Skill 实现。
