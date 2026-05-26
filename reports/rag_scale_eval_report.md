# RAG Scale Eval Report

**Generated**: 2026-05-26T12:49:26.840437+00:00

## Summary

| Metric | metadata_keyword | bm25 |
|---|---|---|
| Passed | 29/30 | 29/30 |
| Avg Latency | 4.5ms | 2.9ms |
| Exact Flight Hit | 14/14 | 14/14 |
| Not Found Pass | 4/5 | 4/5 |

## Cases

- [metadata_keyword] scale_001: MU105 有餐食吗 -> fn=MU105 PASS
- [metadata_keyword] scale_002: MU105 行李能带多少 -> fn=MU105 PASS
- [metadata_keyword] scale_003: MU150 是什么机型 -> fn=MU150 PASS
- [metadata_keyword] scale_004: MU120 几点起飞 -> fn=MU120 PASS
- [metadata_keyword] scale_005: MU180 延误了怎么办 -> fn=MU180 PASS
- [metadata_keyword] scale_006: MU200 可以升舱吗 -> fn=MU200 PASS
- [metadata_keyword] scale_007: MU130 退票规则是什么 -> fn=MU130 PASS
- [metadata_keyword] scale_008: 查一下 MU110 的航班信息 -> fn=MU110 PASS
- [metadata_keyword] scale_009: MU299 有什么信息 -> fn=MU299 PASS
- [metadata_keyword] scale_010: 有哪些上海到北京的航班 -> fn=MU100 PASS
- [metadata_keyword] scale_011: 哪些航班是宽体机 -> fn=MU204 PASS
- [metadata_keyword] scale_012: 哪些航班没有餐食 -> fn=MU205 PASS
- [metadata_keyword] scale_013: 哪些航班延误风险较高 -> fn=MU801 PASS
- [metadata_keyword] scale_014: 哪些航班可以升舱到商务舱 -> fn=MU001 PASS
- [metadata_keyword] scale_015: 有哪些深圳到上海的航班 -> fn=MU103 PASS
- [metadata_keyword] scale_016: 有哪些哈尔滨到上海的航班 -> fn=MU104 PASS
- [metadata_keyword] scale_017: ZZ999 有什么信息 -> fn=None PASS
- [metadata_keyword] scale_018: 不存在的航班 MU999 有餐食吗 -> fn=None PASS
- [metadata_keyword] scale_019: MU999 是什么机型 -> fn=None PASS
- [metadata_keyword] scale_020: CZ3100 有餐食吗 -> fn=None PASS
- [metadata_keyword] scale_021: MU201 的航班还有哪些 -> fn=MU201 FAIL
- [metadata_keyword] scale_022: Flights from Shanghai to Beijing -> fn=MU100 PASS
- [metadata_keyword] scale_023: Which flights have no meal service? -> fn=MU100 PASS
- [metadata_keyword] scale_024: MU105 meal service -> fn=MU105 PASS
- [metadata_keyword] scale_025: MU105 baggage allowance -> fn=MU105 PASS
- [metadata_keyword] scale_026: 北京飞广州有哪些航班 -> fn=MU102 PASS
- [metadata_keyword] scale_027: 西安到上海的航班有餐食吗 -> fn=MU105 PASS
- [metadata_keyword] scale_028: MU150 aircraft type -> fn=MU150 PASS
- [metadata_keyword] scale_029: MU180 information -> fn=MU180 PASS
- [metadata_keyword] scale_030: MU250 的登机口和航站楼 -> fn=MU250 PASS
- [bm25] scale_001: MU105 有餐食吗 -> fn=MU105 PASS
- [bm25] scale_002: MU105 行李能带多少 -> fn=MU105 PASS
- [bm25] scale_003: MU150 是什么机型 -> fn=MU150 PASS
- [bm25] scale_004: MU120 几点起飞 -> fn=MU120 PASS
- [bm25] scale_005: MU180 延误了怎么办 -> fn=MU180 PASS
- [bm25] scale_006: MU200 可以升舱吗 -> fn=MU200 PASS
- [bm25] scale_007: MU130 退票规则是什么 -> fn=MU130 PASS
- [bm25] scale_008: 查一下 MU110 的航班信息 -> fn=MU110 PASS
- [bm25] scale_009: MU299 有什么信息 -> fn=MU299 PASS
- [bm25] scale_010: 有哪些上海到北京的航班 -> fn=MU153 PASS
- [bm25] scale_011: 哪些航班是宽体机 -> fn=MU204 PASS
- [bm25] scale_012: 哪些航班没有餐食 -> fn=MU205 PASS
- [bm25] scale_013: 哪些航班延误风险较高 -> fn=MU801 PASS
- [bm25] scale_014: 哪些航班可以升舱到商务舱 -> fn=MU001 PASS
- [bm25] scale_015: 有哪些深圳到上海的航班 -> fn=MU153 PASS
- [bm25] scale_016: 有哪些哈尔滨到上海的航班 -> fn=MU153 PASS
- [bm25] scale_017: ZZ999 有什么信息 -> fn=None PASS
- [bm25] scale_018: 不存在的航班 MU999 有餐食吗 -> fn=None PASS
- [bm25] scale_019: MU999 是什么机型 -> fn=None PASS
- [bm25] scale_020: CZ3100 有餐食吗 -> fn=None PASS
- [bm25] scale_021: MU201 的航班还有哪些 -> fn=MU201 FAIL
- [bm25] scale_022: Flights from Shanghai to Beijing -> fn=MU108 PASS
- [bm25] scale_023: Which flights have no meal service? -> fn=MU153 PASS
- [bm25] scale_024: MU105 meal service -> fn=MU105 PASS
- [bm25] scale_025: MU105 baggage allowance -> fn=MU105 PASS
- [bm25] scale_026: 北京飞广州有哪些航班 -> fn=MU153 PASS
- [bm25] scale_027: 西安到上海的航班有餐食吗 -> fn=MU118 PASS
- [bm25] scale_028: MU150 aircraft type -> fn=MU150 PASS
- [bm25] scale_029: MU180 information -> fn=MU180 PASS
- [bm25] scale_030: MU250 的登机口和航站楼 -> fn=MU250 PASS
