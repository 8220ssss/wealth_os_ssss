# 每日自动生成说明

## 目标
- 一键生成“今日课程 + 市场简报 + 周摘要”
- 自动按固定格式写入知识库
- 支持用本地 cron 每天固定时间运行

## 输出位置
- `outputs/daily/YYYY-MM-DD-lesson.md`
- `outputs/daily/YYYY-MM-DD-market-brief.md`
- `outputs/weekly/YYYY-Www.md`
- `outputs/knowledge_base/entries/YYYY-MM-DD.md`
- `outputs/logs/daily_generation.log`

## 一键运行
在项目根目录运行：

```bash
bash scripts/run_daily_generation.sh
```

效果：
- 自动联网抓取主要市场指数
- 自动抓取市场与 HBM 相关新闻
- 若配置了 `OPENAI_API_KEY`，会自动生成完整中文内容
- 自动拆分输出为“今日课程”和“市场简报”两个 daily 文件
- 若未配置 API Key，则退回到可用的规则化版本
- 自动刷新本周浓缩版与知识库条目

## 环境配置
先复制环境模板：

```bash
cp scripts/daily_generation.env.example scripts/daily_generation.env
```

然后填写：
- `OPENAI_API_KEY`
- `OPENAI_MODEL`

## 安装 cron
默认会安装为每天 `08:05` 自动运行：

```bash
bash scripts/install_daily_cron.sh
```

如需自定义时间，可传入 cron 表达式：

```bash
bash scripts/install_daily_cron.sh "30 7 * * *"
```

## 当前说明
- 市场与新闻抓取依赖外网可访问
- 完整内容生成依赖模型 API 可访问
- 若网络或 API 不可用，脚本仍会生成可编辑的降级版本
- weekly 会按“市场 / 组合 / 学习 / 研究 / 风险 / 下周任务”结构自动聚合
