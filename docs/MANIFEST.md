# manifest 规格

manifest 是**用例 → 自动化文件 → 字段断言**的机器可读契约，`execution-design` 节点的产物。
它存在的唯一目的：让「我说全测了」变成「机器能核对每条用例落在哪个文件、每个字段被哪条断言拦住」。

- 模板：`assets/manifest-template.json`
- 可跑的完整示例：`assets/manifest.example.json`（对应 `demo-checkout` 示例，能真实通过校验）
- 自检：`./scripts/qa.sh lint-manifest <path>`

```bash
./scripts/qa.sh lint-manifest tests/qa/functional/<feature>/04-execution-manifest.json
# 文件还没写完、只想校结构：
./scripts/qa.sh lint-manifest <path> --allow-missing-files
```

用 JSON 而不是 YAML 是有意的：JSON 走 Python 标准库，YAML manifest 需要额外装 PyYAML，多一个陌生人踩空的点。

## 字段

| 字段 | 必填 | 规则 |
| --- | --- | --- |
| `default_profile` | 是 | 只能是 `full` |
| `profiles` | 是 | 必须含 `full` 键；值为「本次执行包含哪些文件」的清单 |
| `functional_cases[]` | 是 | 至少一条。每条需 `case_id` / `title` / `priority` / `execution_type` |
| `functional_cases[].execution_type` | 是 | **子串匹配**：含 `playwright` / `httprunner` / `pytest` 即识别，写 `manual` 表示人工 |
| `functional_cases[].spec_file` | 建议 | 只写文件名。会在 `tests/e2e/specs/<feature>/`、`specs/live/`、`specs/boundary/` 里找 |
| `api_cases[]` | 是（可为空数组） | 键必须存在，值可空 |
| `api_cases[].must_automate` | 否 | 为 `true` 时，必须有 `field_matrix` 行的 `covered_by_api_case` 指向它 |
| `field_matrix[]` | 是（非空） | 每个要断言的字段一行。需 `endpoint` / `field_path` / `data_type` / `priority` / `status` |
| `field_matrix[].status` | 是 | 只能是 `covered` / `manual` / `blocked` |
| `field_matrix[].status=covered` | — | 还要 `covered_by_api_case` + `file` + `locator`，且 **`file` 里必须真的出现 `field_path`** |
| `field_matrix[].status=blocked` | — | 必须给 `blocked_reason` |
| `automation_files[]` | 建议 | 每项 `file` 指向的文件必须存在 |
| `scope.frontend` | 否 | `true` → manifest 里必须出现至少一个 Playwright 文件 |
| `scope.backend` | 否 | `true` → manifest 里必须出现至少一个 HTTPRunner 文件 |

## 校验会拦什么（按踩坑频率排序）

1. **`field_matrix` 的 `field_path` 在文件里找不到** —— 最常见。`field_path` 不是描述，是「断言必须指向的字段路径」。允许分段命中（`data.coupon` + `code` 分别出现）。
2. **`must_automate` 的接口用例没有任何字段指向它** —— 声明了要自动化，实际没人做。
3. **HTTPRunner 的 case 没落到 teststep** —— 每个 `httprunner` 用例，必须有一条 `- name:` 里含该 `case_id` 的 step（或者写进 `automation_waivers` 并给出 `reason` + `approved_by`）。
4. **HTTPRunner 断言深度不够** —— 每个 teststep 的 `validate:` 里必须至少一条 `check: body.*`。只断言 `status_code` 视为无效断言。
5. **P0 数据交互用例没有网络断言** —— 标题含 filter/search/view/sort/delete/export/create/update/sync/筛选/搜索/切换/排序/删除/导出/创建/更新/同步 且 `execution_type` 含 `playwright` 的 P0 用例，其 spec 必须有 `waitForRequest|waitForResponse|expectGraphQLRequest`。
6. **空 catch / 短路断言** —— `waitForResponse` 后 30 行内出现空 `catch {}`；或用 `response.json()` 却没有任何 `expect(`；或核心断言被 `if (count >= N)` 门控而没有失败分支。
7. **`scope` 声明了但文件类型不对** —— 说测前端却没有 Playwright 文件，反之亦然。

## 和用例表的关系

```
02-functional-cases.md   10 列用例表（人写，SoT）
        ↓ case_id / title / priority / execution_type
04-execution-manifest.json   （人写，机器读）
        ↓ file + locator
coupon.spec.ts / demo-coupon.yml   （断言必须打到 field_path）
```

用例表里多出来的用例不进 manifest 不算错，但 `can-close` 阶段的 G4/G6 会按条款覆盖率和字段矩阵对账 —— 漏掉的会以「无用例守护」或字段缺口的形式暴露。