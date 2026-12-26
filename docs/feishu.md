# 飞书实验文档

在实验记录中打开实验，填写实验正文。工具栏插入 Markdown，预览不联网。「导出 Markdown」包含当前表单未保存的内容。复制实验保留参数和设置，清空正文、指标与结论。实验记录仍以PostgreSQL 为准。

## 开通

1. 在 [飞书开放平台](https://open.feishu.cn/app) 创建企业自建应用，按 [创建文档](https://open.feishu.cn/document/server-docs/docs/docs/docx-v1/document/create)、[创建块](https://open.feishu.cn/document/server-docs/docs/docs/docx-v1/document-block/create) 和 [读取文本](https://open.feishu.cn/document/server-docs/docs/docs/docx-v1/document/raw_content) 页面给应用开通文档读写权限，发布应用并完成租户审批。
2. 给应用身份授予目标云空间文件夹编辑权限。使用文件夹链接中 folder/ 后面的 token，不包括查询参数。该目录中已有访问权的成员可能读到新文档。
3. 在项目根目录 .env 增加以下三行。凭据只在本机填写，保留原有 Zotero 配置。

```dotenv
FEISHU_APP_ID=
FEISHU_APP_SECRET=
FEISHU_FOLDER_TOKEN=
```

4. 重启 python web_app.py。保存实验并重新打开，在底部点击「同步到飞书」。配置检测仅检查变量，实际权限在首次请求时验证。

## 读写边界

确认同步会把该版本的全部实验字段发往飞书。首版创建文档，以后每次确认在同一文档追加完整版本。相同版本成功后不重复写。标题、列表会转换为飞书块，表格、代码、加粗等保留 Markdown 文本。没有实时双向同步。修改文件夹配置不会移动已关联文档。删除本地记录不会删除云端内容。若创建请求中断，请先核对目标文件夹是否已存在文档。

可在聊天中输入「读取飞书实验 #1 的最新结论」。模型只能调用 read_experiment 读取关联文档末尾最多 6000 个字符，内容会进入模型上下文。应用的写工具由工作台确认后单独启动。未知编号、未关联文档不能读取。删除这三个环境变量并重启即可停用。
