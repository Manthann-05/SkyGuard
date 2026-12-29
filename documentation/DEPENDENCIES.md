# Dependencies & Libraries

Dependency manifests are authoritative: root `pyproject.toml`/`uv.lock` for Python and
`package.json`/`pnpm-lock.yaml` for the web workspace.

---

## Runtime requirements

| Runtime    | Version                            |
| ---------- | ---------------------------------- |
| Python     | `>=3.12,<3.13`                     |
| Node.js    | 22 (web Docker image uses Node 22) |
| pnpm       | 10.33.4                            |
| PostgreSQL | 16 with TimescaleDB extension      |
| Redis      | 7                                  |
| ESP-IDF    | 5.4.x for ESP32-S3 firmware        |

## Python workspace

| Package                                           | Role                                           |
| ------------------------------------------------- | ---------------------------------------------- |
| FastAPI, Uvicorn, Pydantic, pydantic-settings     | API and typed configuration                    |
| SQLAlchemy, asyncpg, Alembic                      | Async database access and schema migrations    |
| Redis                                             | Stream and Pub/Sub messaging                   |
| NumPy, pandas, scikit-learn, LightGBM, SHAP, ONNX | Data preparation, evaluation, modeling, export |
| httpx                                             | External data retrieval and HTTP clients       |
| TensorFlow (optional `tflite-export` extra)       | Export the int8 edge model                     |
| pytest, pytest-asyncio, Ruff, mypy                | Tests and static checks                        |

## Web workspace

| Package                          | Role                                       |
| -------------------------------- | ------------------------------------------ |
| Next.js 15, React 19, TypeScript | Web application                            |
| Three.js, React Three Fiber      | Landing-page visualization                 |
| ONNX Runtime Web                 | Browser-side Fault Lab inference           |
| Tailwind CSS 4                   | Styling                                    |
| ESLint, TypeScript, Prettier     | Lint, typecheck, and formatting            |
| `@skyguard/contracts`            | Generated API types shared by the frontend |

## Firmware components

ESP-IDF supplies Wi-Fi, I2C, HTTPS, NVS, SPIFFS, and FreeRTOS APIs. The project manifest pins the
Espressif `esp-tflite-micro` component to `^1.4.4`. Firmware setup and host-native checks are
documented in [`../firmware/esp32/README.md`](../firmware/esp32/README.md).

Install the workspace from the repository root with `uv sync` and `pnpm install --frozen-lockfile`.
Do not add a major dependency without recording the rationale and getting approval.
