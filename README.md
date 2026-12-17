# VisualSimplex

[![Tests](https://github.com/fedeRizzi04/visualsimplex/actions/workflows/tests.yml/badge.svg)](https://github.com/fedeRizzi04/visualsimplex/actions/workflows/tests.yml)
[![Coverage](https://img.shields.io/endpoint?url=https://federizzi04.github.io/visualsimplex/coverage.json)](https://github.com/fedeRizzi04/visualsimplex/actions/workflows/tests.yml)
[![Python](https://img.shields.io/badge/python-3.12%2B-blue)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Live demo](https://img.shields.io/badge/live%20demo-GitHub%20Pages-purple)](https://federizzi04.github.io/visualsimplex/)

VisualSimplex was created to help students understand the simplex algorithm by showing how a solution evolves one pivot at a time, instead of presenting only the final result.

**[Try it online](https://federizzi04.github.io/visualsimplex/)**

![VisualSimplex solving a small LP problem one pivot at a time](assets/demo.gif)

## The web app

Using the library can be hard for people not keen on programming (or simply time consuming). For this reason there is also a [static website](https://federizzi04.github.io/visualsimplex/) that runs the library under the hood, directly in the browser. You enter an LP problem and get all the steps to the result, each one with its explanation:

- The chosen pivot
- The entering and leaving variables
- The current solution given by the current basis

If a problem is unbounded or infeasible, or the chosen pivot rule cycles, an explanation is given as well. All the computations use exact fractions, so there are no rounding errors.

For problems with two variables there is also a graphical view, next to the tableau. It shows how the basic solution moves in the plane while the simplex goes on. Every variable stands for a constraint, the non-negativity one for the original variables and its own constraint for every slack, so every line is named with its variable. At each step the entering variable tells which constraint the point leaves, and the leaving variable tells which constraint the point reaches (in a degenerate step the point does not move).

![Plane view of a problem with two variables, the basic solution moves at every step](assets/plane.gif)

There are also some examples that you can load with one click: 2D problems (also with initialization, degenerate, unbounded or infeasible) and Beale's example, where Dantzig's rule cycles.

The web app currently presents the steps selected by the configured rules. Students cannot choose the next pivot themselves yet, although the Python library can perform any valid pivot. Interactive pivot selection is planned for a future version.

## The library

The current version supports feasible-basis initialization with the Balinski–Gomory method and the optimization phase of the primal simplex method. Entering and leaving variables are selected through configurable rules chosen from those currently implemented.

The library is not yet published on PyPI, but it can be installed from GitHub:

```
pip install git+https://github.com/fedeRizzi04/visualsimplex
```

An example of usage to solve a simple LP problem:

```python
from visualsimplex import LPProblem, SimplexAlgorithm, dantzig_rule

# max z = 3x1 + 5x2
# s.t. x1 <= 4, 2x2 <= 12, 3x1 + 2x2 <= 18
problem = LPProblem.from_coefficients("max", (3, 5), [((1, 0), "<=", 4), ((0, 2), "<=", 12), ((3, 2), "<=", 18)])

report = SimplexAlgorithm(entering_rule=dantzig_rule).solve_inequality_form(problem)
print(report)
```

Each tableau has the value of -w and the reduced costs in the first row, then one row per constraint. The column on the left is the right-hand side. Since the problem is turned into a minimization (w = -z), the objective value printed is the one of w.

```
Initial tableau:
   | x1  x2  sl0  sl1  sl2
 0 | -3  -5    0    0    0
---+----------------------
 4 |  1   0    1    0    0
12 |  0   2    0    1    0
18 |  3   2    0    0    1
Basis: sl0 = 4, sl1 = 12, sl2 = 18
Objective value: 0

Step 1: pivot step: x2 enters the basis, sl1 leaves the basis. The pivot value is: 2
   | x1  x2  sl0  sl1  sl2
30 | -3   0    0  5/2    0
---+----------------------
 4 |  1   0    1    0    0
 6 |  0   1    0  1/2    0
 6 |  3   0    0   -1    1
Basis: x2 = 6, sl0 = 4, sl2 = 6
Objective value: -30

Step 2: pivot step: x1 enters the basis, sl2 leaves the basis. The pivot value is: 3
   | x1  x2  sl0   sl1   sl2
36 |  0   0    0   3/2     1
---+------------------------
 2 |  0   0    1   1/3  -1/3
 6 |  0   1    0   1/2     0
 2 |  1   0    0  -1/3   1/3
Basis: x1 = 2, x2 = 6, sl0 = 2
Objective value: -36

Status: optimal
an optimal feasible basis has been reached
```

## Project structure

- **`visualsimplex`** is the core Python library. It models linear programming problems, runs the algorithm through the tableau representation and records each pivot step.
- **`visualsimplex-bridge`** is a small adapter for the web app. It exposes a JSON-based interface, builds the corresponding Python objects and translates the results back into JSON.
- **`web`** is a static application that runs the library directly in the browser through the bridge, providing a ready-to-use visual walkthrough without a backend.

## Status

VisualSimplex is an early-stage educational project. Its API may change frequently and its results may be incorrect, so always verify them before relying on them.
