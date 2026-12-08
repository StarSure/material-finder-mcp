---
name: primary-materials
description: 用户说出小学资料名称或用途时，查找匹配的练习、试卷及已有网盘领取链接。
---

# 小学资料查询

把用户的原话传给 `search_materials` 的 `name` 参数。例如 `name="五年级上册人教版数学期末卷，带答案"`。用户只说资料名也可以查；有歧义时再补问影响匹配的条件。

给出 1–3 条匹配记录，每条包括资料名和完整 `share_url`。有 `folder` 或 `access_code` 时一并给出。`link_status` 为“可打开”表示本次查到分享内有文件，返回“待核验”时要明确说明。`notes` 有待核信息时须一并说明。

`no_match` 表示目录暂无符合条件的记录。`catalog_unavailable` 表示当前无法读取目录，`partial` 表示在线查询暂不可用。`demo` 仅用于演示，示例地址不能领取资料。无结果时只报告当前状态。
