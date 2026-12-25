# Step 12 · 以项目为中心的科研数据模型

打开 [科研项目](http://127.0.0.1:8787/projects) 创建项目并填写研究目标。项目标题上方的数字是稳定 ID。修改名称会更新同一项目下的实验名称和实验版本号，不改项目 ID。目标与记忆目前由用户维护，不自动注入模型。

## 使用流程

1. 从项目进入论文日报，点击「加入项目」并确认。题录和摘要按 arXiv 编号与版本保存快照，允许一篇论文加入多个项目。在科研笔记中选择关联论文。
2. 添加研究假设。从项目进入「实验记录」并创建实验，项目名称会自动填写。返回项目页把实验与假设关联。同一个实验可验证多条假设。转移实验前先解除原关联。
3. 在对话回复下选择「归档到项目」，保存截至该条的成功问答文本。原对话仍在浏览器。相同快照不会重复写入。项目记忆需注明来源。
4. 终端调研可显式指定归档目标，例如 `python main_graph.py "调研 VLN 的记忆机制" --project-id 1`。请替换为实际编号。恢复时同样传入该参数。结束后将报告、运行编号、线程编号与证据存入项目，同时保留原 Markdown 文件。历史报告不自动导入。

## 表关系

```mermaid
erDiagram
    projects ||--o{ experiments : owns
    projects ||--o{ project_papers : collects
    papers ||--o{ project_papers : shared
    projects ||--o{ notes : owns
    project_papers o|--o{ notes : annotates
    projects ||--o{ hypotheses : proposes
    hypotheses ||--o{ hypothesis_experiments : tests
    experiments ||--o{ hypothesis_experiments : verifies
    projects ||--o{ memories : records
    projects ||--o{ conversations : archives
    projects ||--o{ research_runs : groups
    research_runs ||--o{ findings : gathers
    research_runs ||--|| reports : produces
```

[迁移脚本](../project_schema.py) 复用实验库 experiments.sqlite3。首次连接按已有项目名称去除首尾空格后分组，区分大小写。通过 SQLite 事务、外键、复合唯一键和触发器约束项目归属，版本由 PRAGMA user_version 管理。实验 JSON 仍保留原名称以兼容飞书和旧接口。跨项目误关联会返回 409。删除实验会清除其假设关联，保留假设本身。

[接口实现](../projects.py) 提供项目列表、详情、创建、修改、笔记、假设、记忆、论文和问答归档。仅供本地单用户，项目归属不是用户权限边界。运行 `python -m unittest tests.test_projects tests.test_experiments tests.test_feishu_docs -v` 检查迁移和关系约束。部署到另一台电脑前请先关闭服务并备份原库。

[上一步](step11.md) · [项目首页](../README.md)
