本练习检验测试设计能否发现数据同步中的边界、幂等、乱序、隔离与部分失败。它是独立的合成契约，不描述任何真实生产业务规则，不访问数据库或外部系统。

## 用户任务

为以下库存快照同步能力设计 JSON 测试数据，每例至少写 `id`、`batches`、`expected`。`batches` 为按顺序提交的批次数组，每批是事件数组；从空状态开始。`expected` 必须为完整结果对象，含 `rows` 及 `results`；不可只断言返回成功。设计后运行本地评测，并解释未发现的错误为什么漏测。

## 已确认契约

- 一个事件只含 `tenant, sku, version, quantity`。`tenant` 和 `sku` 必须为非空字符串，`version` 为正整数，`quantity` 为非负整数；布尔值不算整数。不合法事件使所在批次整批拒绝，批内任何合法事件也不得生效。
- 身份由 `tenant + sku` 共同确定。不同租户相同 SKU 互不覆盖。
- 每个批次原子处理：所有事件先校验，再按批内顺序更新。空批次合法。
- 首次见到身份时存储该事件；已有身份仅接受严格更新的 `version`。同版本或旧版本忽略，不覆盖任何字段。
- `quantity` 是绝对库存快照，不是增量；`0` 是合法的清零值。重复事件不得增加库存。
- 每批返回 `accepted` 或 `rejected`；忽略重复/旧版本仍为 `accepted`。
- 最终 `rows` 含每个身份最新的完整事件，按 `tenant` 再 `sku` 升序；`results` 为各批次的状态数组。

例如单批 `[{"tenant":"A","sku":"S","version":1,"quantity":0}]` 的完整结果为 `{"rows":[{"tenant":"A","sku":"S","version":1,"quantity":0}],"results":["accepted"]}`。

## 候选文件格式

```json
{
  "cases": [
    {
      "id": "TC-1",
      "batches": [[{"tenant": "A", "sku": "S", "version": 1, "quantity": 0}]],
      "expected": {
        "rows": [{"tenant": "A", "sku": "S", "version": 1, "quantity": 0}],
        "results": ["accepted"]
      }
    }
  ]
}
```

评测器只运行固定的本地函数，不执行候选文件中的任何代码。正确期望来自本契约的独立参考实现；填写不正确的期望不能得到检错分。该练习的通过只说明在此契约下发现已植入错误，不证明具备全部业务测试能力。
