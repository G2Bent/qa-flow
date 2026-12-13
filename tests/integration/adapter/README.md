# tests/integration/<HTTPRUNNER_DIR>

接口自动化落这里。目录名由 `qa.env` 的 `HTTPRUNNER_DIR` 决定（默认 `adapter`），
也可以用业务域命名（`order` / `payment` / `user`），一个域一个目录。

约定：

- 一个 YAML 文件 = 一个接口场景；文件名带用例 ID 或语义名。
- **每个 step 必须带 `rt` 断言**：`assert: ["${rt($response)}", "lt", 3000]`，或显式写 `# rt-exempt: <理由>`。
  这是 [CLOSE-GATE-10] 的硬要求 —— 性能不是可选项。
- 断言要打在声明的字段上（`field_matrix`），不是「响应里任意位置出现这个值」。
- 运行期 env（`$token`、`$seed_*` 等）从 `tests/qa/test-data/seeds/catalog.json` 派生，写进 `qa.env`，不要硬编码进 YAML 或提交实例值。

运行：

```bash
hrp run tests/integration/adapter/xxx.yaml
```
