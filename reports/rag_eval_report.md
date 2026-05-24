# RAG Eval Report

**Generated**: 2026-05-24T09:01:31.339874+00:00

## Summary

| Metric | Value |
|---|---|
| Total | 12 |
| Passed | 12 |
| Failed | 0 |
| Pass Rate | 100.0% |

## Cases

| # | Case | Query | Result | Answer | Chunks | Sources |
|---|---|---|---|---|---|---|
| 1 | rag_01 | MU201 有什么信息 | PASS | MU201（Shanghai Hongqiao -> Beijing Capital）：A321，2099-12-31 09:30 → 2099-12-31 1 | flight_knowledge_20_p001_c001 | flight_knowledge_20.pdf |
| 2 | rag_02 | MU201 有餐食吗 | PASS | MU201（Shanghai Hongqiao -> Beijing Capital）的餐食服务：经济舱提供简餐和饮品；高级经济舱提供正餐和饮品；商务舱提供中西 | flight_knowledge_20_p001_c001 | flight_knowledge_20.pdf |
| 3 | rag_03 | MU201 行李能带多少 | PASS | MU201（Shanghai Hongqiao -> Beijing Capital）的行李规定：经济舱免费托运行李 20kg，手提行李 7kg；高级经济舱免费 | flight_knowledge_20_p001_c001 | flight_knowledge_20.pdf |
| 4 | rag_04 | MU201 是什么机型 | PASS | MU201（Shanghai Hongqiao -> Beijing Capital）的机型为 A321  来源：flight_knowledge_20.pdf | flight_knowledge_20_p001_c001 | flight_knowledge_20.pdf |
| 5 | rag_05 | 有哪些上海到北京的航班 | PASS | 离线航班知识库中符合条件的航班：  / 航班 / 航线 / 起飞 / 到达 / 机型 / /------/------/------/------/------ | flight_knowledge_20_p001_c006, flight_knowledge_20_p001_c001 | flight_knowledge_20.pdf |
| 6 | rag_06 | 哪些航班可以升舱到商务舱 | PASS | 离线航班知识库中符合条件的航班：  / 航班 / 航线 / 起飞 / 到达 / 机型 / /------/------/------/------/------ | flight_knowledge_20_p001_c001, flight_knowledge_20_p001_c003 | flight_knowledge_20.pdf |
| 7 | rag_07 | ZZ999 有什么信息 | PASS | 离线航班知识库中没有找到相关信息。该模块不提供实时航班查询。如需查询实时航班信息，请使用各航空公司官网或航旅纵横等第三方平台。 | — | — |
| 8 | rag_08 | MU801 延误了怎么办 | PASS | MU801（Shanghai Hongqiao -> Harbin Taiping）延误政策：哈尔滨冬季大雪和低能见度是主要延误原因。延误 2 小时以内提供热饮 | flight_knowledge_20_p001_c019 | flight_knowledge_20.pdf |
| 9 | rag_09 | MU203 升舱多少钱 | PASS | MU203（Shanghai Hongqiao -> Beijing Capital）升舱信息：经济舱升高级经济舱补差价约 300 元；经济舱升商务舱补差价约  | flight_knowledge_20_p001_c003 | flight_knowledge_20.pdf |
| 10 | rag_10 | 哪些航班没有餐食 | PASS | 离线航班知识库中符合条件的航班：  / 航班 / 航线 / 起飞 / 到达 / 机型 / /------/------/------/------/------ | flight_knowledge_20_p001_c001, flight_knowledge_20_p001_c003 | flight_knowledge_20.pdf |
| 11 | rag_11 | MU201 几点起飞 | PASS | MU201（Shanghai Hongqiao -> Beijing Capital）计划起飞时间 2099-12-31 09:30，预计到达时间 2099-1 | flight_knowledge_20_p001_c001 | flight_knowledge_20.pdf |
| 12 | rag_12 | MU201 退票要多少钱 | PASS | MU201（Shanghai Hongqiao -> Beijing Capital）退票规则：MU201 全价票起飞前 24 小时以上退票收取 5% 手续费， | flight_knowledge_20_p001_c001 | flight_knowledge_20.pdf |

## Detailed Answers

### rag_01 — MU201 有什么信息

**Status**: PASS  

MU201（Shanghai Hongqiao -> Beijing Capital）：A321，2099-12-31 09:30 → 2099-12-31 12:00 | T2 登机口 B16 | 舱位：economy, premium_economy, business

来源：flight_knowledge_20.pdf 第 1 页，chunk_id=flight_knowledge_20_p001_c001。

---

### rag_02 — MU201 有餐食吗

**Status**: PASS  

MU201（Shanghai Hongqiao -> Beijing Capital）的餐食服务：经济舱提供简餐和饮品；高级经济舱提供正餐和饮品；商务舱提供中西式正餐、甜点和全程饮品服务。

来源：flight_knowledge_20.pdf 第 1 页，chunk_id=flight_knowledge_20_p001_c001。

---

### rag_03 — MU201 行李能带多少

**Status**: PASS  

MU201（Shanghai Hongqiao -> Beijing Capital）的行李规定：经济舱免费托运行李 20kg，手提行李 7kg；高级经济舱免费托运 25kg；商务舱免费托运 30kg，手提行李 2件共 14kg。超重每公斤按全价票 1.5% 收费。

来源：flight_knowledge_20.pdf 第 1 页，chunk_id=flight_knowledge_20_p001_c001。

---

### rag_04 — MU201 是什么机型

**Status**: PASS  

MU201（Shanghai Hongqiao -> Beijing Capital）的机型为 A321

来源：flight_knowledge_20.pdf 第 1 页，chunk_id=flight_knowledge_20_p001_c001。

---

### rag_05 — 有哪些上海到北京的航班

**Status**: PASS  

离线航班知识库中符合条件的航班：

| 航班 | 航线 | 起飞 | 到达 | 机型 |
|------|------|------|------|------|
| MU210 | Beijing Capital -> Shanghai Ho | 2099-12-31 10:00 | 2099-12-31 12:30 | A321 |
| MU201 | Shanghai Hongqiao -> Beijing C | 2099-12-31 09:30 | 2099-12-31 12:00 | A321 |
| MU202 | Shanghai Hongqiao -> Beijing C | 2099-12-31 14:00 | 2099-12-31 16:30 | B737-800 |
| MU203 | Shanghai Hongqiao -> Beijing C | 2099-12-31 19:00 | 2099-12-31 21:30 | A320neo |
| MU204 | Shanghai Hongqiao -> Beijing C | 2099-12-31 10:30 | 2099-12-31 13:00 | A330-300 |

（来源：离线模拟航班知识库，非实时数据）

---

### rag_06 — 哪些航班可以升舱到商务舱

**Status**: PASS  

离线航班知识库中符合条件的航班：

| 航班 | 航线 | 起飞 | 到达 | 机型 |
|------|------|------|------|------|
| MU201 | Shanghai Hongqiao -> Beijing C | 2099-12-31 09:30 | 2099-12-31 12:00 | A321 |
| MU203 | Shanghai Hongqiao -> Beijing C | 2099-12-31 19:00 | 2099-12-31 21:30 | A320neo |
| MU204 | Shanghai Hongqiao -> Beijing C | 2099-12-31 10:30 | 2099-12-31 13:00 | A330-300 |
| MU205 | Shanghai Hongqiao -> Beijing C | 2099-12-31 07:00 | 2099-12-31 09:30 | A321 |
| MU211 | Beijing Capital -> Shanghai Ho | 2099-12-31 15:00 | 2099-12-31 17:30 | B787-9 |

（来源：离线模拟航班知识库，非实时数据）

---

### rag_07 — ZZ999 有什么信息

**Status**: PASS  

离线航班知识库中没有找到相关信息。该模块不提供实时航班查询。如需查询实时航班信息，请使用各航空公司官网或航旅纵横等第三方平台。

---

### rag_08 — MU801 延误了怎么办

**Status**: PASS  

MU801（Shanghai Hongqiao -> Harbin Taiping）延误政策：哈尔滨冬季大雪和低能见度是主要延误原因。延误 2 小时以内提供热饮和姜茶；延误 2-4 小时提供热餐；延误 4 小时以上提供住宿。因大雪关闭跑道时，可免费改签至 MU803/MU805 或全额退票。哈尔滨机场有除冰保障团队，通常除冰后 30-60 分钟可起飞。

来源：flight_knowledge_20.pdf 第 1 页，chunk_id=flight_knowledge_20_p001_c019。

---

### rag_09 — MU203 升舱多少钱

**Status**: PASS  

MU203（Shanghai Hongqiao -> Beijing Capital）升舱信息：经济舱升高级经济舱补差价约 300 元；经济舱升商务舱补差价约 800 元。晚间航班商务舱升舱体验更佳。

来源：flight_knowledge_20.pdf 第 1 页，chunk_id=flight_knowledge_20_p001_c003。

---

### rag_10 — 哪些航班没有餐食

**Status**: PASS  

离线航班知识库中符合条件的航班：

| 航班 | 航线 | 起飞 | 到达 | 机型 |
|------|------|------|------|------|
| MU201 | Shanghai Hongqiao -> Beijing C | 2099-12-31 09:30 | 2099-12-31 12:00 | A321 |
| MU203 | Shanghai Hongqiao -> Beijing C | 2099-12-31 19:00 | 2099-12-31 21:30 | A320neo |
| MU204 | Shanghai Hongqiao -> Beijing C | 2099-12-31 10:30 | 2099-12-31 13:00 | A330-300 |
| MU211 | Beijing Capital -> Shanghai Ho | 2099-12-31 15:00 | 2099-12-31 17:30 | B787-9 |
| MU301 | Shanghai Pudong -> Guangzhou B | 2099-12-31 08:00 | 2099-12-31 10:40 | A330-300 |

（来源：离线模拟航班知识库，非实时数据）

---

### rag_11 — MU201 几点起飞

**Status**: PASS  

MU201（Shanghai Hongqiao -> Beijing Capital）计划起飞时间 2099-12-31 09:30，预计到达时间 2099-12-31 12:00

来源：flight_knowledge_20.pdf 第 1 页，chunk_id=flight_knowledge_20_p001_c001。

---

### rag_12 — MU201 退票要多少钱

**Status**: PASS  

MU201（Shanghai Hongqiao -> Beijing Capital）退票规则：MU201 全价票起飞前 24 小时以上退票收取 5% 手续费，24 小时以内收取 10%；折扣票退票收取 20%-50% 手续费视折扣力度而定。

来源：flight_knowledge_20.pdf 第 1 页，chunk_id=flight_knowledge_20_p001_c001。

---

