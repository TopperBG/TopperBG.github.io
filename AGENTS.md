# Atlas commits

- Before every commit for the atlas, run `python scripts/bump-map-version.py`.
- Include `map/data/map-version.json`, `map/index.html`, and `map/renewables.html` in that same commit.
- Run `python scripts/bump-map-version.py --check` before publishing.
- The current displayed version must match in the map title, compact filter header, build metadata, debug output, and renewable inventory.
- Preserve historical snapshots, source URLs, data-schema versions and third-party library versions when updating the atlas version.
- Automated update workflows must also bump and stage the version before publishing each generated commit. Do this after synchronizing with main, then amend the generated commit so concurrent cache jobs inherit the latest version.

## Защита на нанесените полигони

- Никога не премахвай, не скривай чрез филтър и не заменяй с точка вече публикуван полигон на действащ енергиен обект само защото източник е недостъпен, записът липсва при обновяване или мощността е коригирана.
- Запази последната проверена геометрия; маркирай несъответствието в health отчета и уведомявай потребителя. Преди умишлено премахване, скриване или съществено съкращаване на контур поискай изрично потвърждение и документирай идентификатора, основанието, източника и версията.
- Прагът 10 MW остава за нови обекти; запазените видими полигони и изрично посочените наследени контури са изключения. Не премахвай записи от списка с изключения без потвърждение.
