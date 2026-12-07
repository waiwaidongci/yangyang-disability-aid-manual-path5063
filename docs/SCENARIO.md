# 无障碍辅具的公共借用说明条目的操作演示

在工程根目录对新库运行 `python3 -m service --db state/demo.sqlite3 demo`。输出逐步列出结构化响应。使用 `python3 -m service actions` 获取其余操作，`find-borrowing-path` 是一个可单独调用的业务入口。按下表准备前置状态后，再执行该动作。

| 步骤 | 动作 | 核对字段或状态 |
| --- | --- | --- |
| 1 | `establish-collection` | `clock` |
| 2 | `grant-reader-scope` | `epoch` |
| 3 | `register-branch-instructions` | `accepted`、`rejected` |
| 4 | `register-branch-instructions` | `replayed` |
| 5 | `find-borrowing-path` | `decision` |
| 6 | `open-borrowing-help` | `decision`、`turn` |
| 7 | `prepare-handoff` | `state` |
| 8 | `issue-handoff` | `state`、`decision` |
| 9 | `register-branch-instructions` | `accepted` |
| 10 | `find-borrowing-path` | `decision` |
| 11 | `advance-reading-clock` | `clock` |
| 12 | `reread-answer` | `changed`、`decision` |
| 13 | `issue-handoff` | HTTP 410 |
| 14 | `refine-question` | `turn` |
| 15 | `revoke-reader-scope` | `epoch` |
| 16 | `find-borrowing-path` | HTTP 403 |
