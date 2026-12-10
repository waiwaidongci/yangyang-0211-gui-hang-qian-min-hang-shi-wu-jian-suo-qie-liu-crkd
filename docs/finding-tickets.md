# 双签寻物单

到达厅同班登记的行李箱（`category='case'`、最新状态为 `found`）由柜台开双签寻物单逐对领回。

## 开单配对

`open-finding-ticket`（operator、admin）每次受理一只单：

- 候选为在架且尚未进入任何寻物单的箱签，按（颜色、签号）排序取前两只。
- 同色余量充足时两张签同色，值班员跑一趟货架即可取齐（`pairing='same_color'`、`shelf_trips=1`）；某色只剩一只时自然与另一色同单（`pairing='mixed'`、`shelf_trips=2`），记不清颜色的旅客一次看两边。
- 单号按到达厅从 1 连续递增；每张单指向两只不同的箱子，全班每只箱子恰好轮到一次（含末号箱），由 `CHECK(first_tag<>second_tag)` 与两个唯一索引兜底。
- 在架不足两只时返回 409。HTTP 下携带 `Idempotency-Key` 重发同一请求会返回首张回执，不会重复开单。

每张单从受理到返回只做常数次有界查询（`LIMIT 2`），不累积批次状态；实测单张内存增量约 12 KiB，低于 96 KiB 上限。

## 原号重试

`finding-ticket`（全部角色）按原单号查询，是只读操作：

- 每次查询都写入一条值班记录（`service_events`），但不新增寻物单，也不占下一位旅客的单号。
- 格子状态按查询时的主账重新判定：若某只箱子在开单后被领回（晚到的 `reclaimed` 事件），该格只写 `{"state":"claimed"}`，另一格仍是原来的箱签；`fetch` 只列仍需去货架取的签号。

## 对账

`finding-ticket-ledger`（operator、admin）汇总到达厅的开单进度：已开单数、已分配签数、仍在架上未分配的签号清单，以及全班是否恰好轮完（`complete`）。
