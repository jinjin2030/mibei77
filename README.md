# mibei

自动抓取 [mibei77.com](https://www.mibei77.com/) 每日免费节点订阅，并随 GitHub Actions 定时更新。

## 产出文件

| 文件 | 来源 | 说明 |
| --- | --- | --- |
| `mibei-v2raytxt` | 「v2ray/小火箭/winxray 等订阅链接」的 `.txt` | 原文件是整段 base64，已解码为明文节点列表（每行一个） |
| `mibei-clash.yaml` | 「Clash Meta 订阅链接」的 `.yaml` | 原样保存，可直接给 Clash / Clash Meta 用 |

## 运行逻辑

1. 抓首页，解析所有标题形如「2026年12月04日免费精选节点xxx条…」的文章，按日期取最新一篇。
2. 打开文章，截取「二、免费节点数据」到「三、」之间的片段。
3. 在片段里取第一个 `.txt` 和第一个 `.yaml` 链接（定位失败时退回全文搜索）。
4. 下载 txt → 识别并解码 base64 → 写成 `mibei-v2raytxt`；下载 yaml → 写成 `mibei-clash.yaml`。

只依赖 Python 标准库，不需要 `pip install`。

## 本地运行

```powershell
D:\App\python\python.exe mibei_fetch.py
```

日期校验、链接提取、解码步骤都会打印到控制台；站点未更新时会提示并沿用最新一篇。

## 部署到 GitHub

```powershell
cd D:\myspace\python\mibei
git init
git add .
git commit -m "init: mibei 订阅自动抓取"
git branch -M main
git remote add origin https://github.com/<你的用户名>/<仓库名>.git
git push -u origin main
```

推送后到仓库 **Settings → Actions → General → Workflow permissions** 选 **Read and write permissions**，否则定时任务无法把结果提交回仓库。之后可在 **Actions** 页手动点 `Run workflow` 验证一次。

## 定时策略

`.github/workflows/mibei-fetch.yml` 里三条 cron（UTC），对应北京时间：

- 06:10 `10 22 * * *`
- 18:10 `10 10 * * *`
- 22:10 `10 14 * * *`

GitHub 定时任务在高峰期可能延迟几分钟到几十分钟，属于正常现象。

## 注意

- 站点对海外 IP 可能返回 Cloudflare 校验页；若 Actions 日志报「首页未找到目标文章」，说明被拦截，可在日志里确认后改用自建 runner 或本机定时任务。
- 抓取失败时脚本以非 0 退出，不会覆盖已有文件。
- 订阅内容来自第三方站点，仅作技术抓取练习与自用，不要二次分发。