# Integration plan (ReMedina)

Branch `integration` = `origin/main` (Amal's 6afa97f) + `game-integration` (ReMedina scenes S1–S7, W, Core, characters)
+ `remedina-backend-ai` (backend/, rafiq/, n8n/, dashboard/, docs/, scripts/, unity_client/, submission/), merged with
`--allow-unrelated-histories`. Layout: `game/`, `models/`, datasets and training scripts from main; everything else from ours.
Only conflict: `.gitignore` (union of both). No file we added is over 50 MB. Amal's 7 character `.glb` files (70–86 MB)
were already on main. Builds (`builds/ReMedina.apk`, `builds/Windows/`) are git-ignored and never committed.

Fast-forward main once the team agrees (main is an ancestor of integration):

```
git fetch origin
git checkout main
git merge --ff-only origin/integration
git push origin main
```
