# The model that learns from new storms

Trained on 116 storms so far, 0 of them learned from by itself. `model.json` is the model as it stands, and every earlier version is in the history of this branch.

Each storm is first judged by the model as it was before, and then learned from. **Open**: seconds of measured proton danger at 10 pfu in which a payload would have worked. **Cleared**: share of the storm in which it may work. **Error**: log loss, lower is better. Nothing uses this model: the simulator and the live trial keep the fixed rule.

In a rehearsal on 14 known storms this was safe, and **it did not make the model better**. Whether it does on new storms is what this branch will show.

| Storm | Danger measured | Open: fixed rule, first model, this model | Cleared: the same | Error: first, this model |
|---|---|---|---|---|
| none yet | | | | |

Design, limits and the rehearsal on 14 known storms: [`LEARNING_MODEL.md`](https://github.com/Abdullah-Muz/AstraMesh/blob/main/docs/results/LEARNING_MODEL.md).
