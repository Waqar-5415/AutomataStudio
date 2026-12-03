# Automata Studio

**Automata Studio** is a Python-based application that demonstrates the complete conversion of a Regular Expression into a simple NFA without epsilon transitions, a Subset DFA, and a Minimized DFA. It provides visual diagrams, transition tables, step-by-step string simulation, and printable reports.

## 1. Project Overview

Automata Studio demonstrates the following stages of automata construction:

**Regular Expression → Simple NFA (no ε-transitions) → Subset DFA → Minimized DFA**

The application is specifically designed and configured for one regular expression.

### Regular Expression

```text
gnp + gg(nn + n + nnn)* + pn
```

### Alphabet

```text
Σ = {g, n, p}
```

### Equivalent Language

```text
L = {gnp, pn} ∪ {ggnᵏ : k ≥ 0}
```

The expression `(nn + n + nnn)*` behaves like `n*` because the alternatives `nn`, `n`, and `nnn` generate arbitrary sequences of one or more `n` symbols, including the empty string through Kleene star.

### Automata Sizes

| Automaton | Number of States |
|---|---:|
| Simple NFA | 14 |
| Subset DFA | 10 |
| Minimized DFA | 6 |
| Hidden Trap State | 1 |

## 2. Features

- **Simple NFA Construction:** Builds an epsilon-free NFA directly using Glushkov’s position construction (nullable, firstpos, lastpos and followpos). This avoids unnecessary intermediate Thompson states.
- **Subset DFA Construction:** Converts the epsilon-free NFA into a DFA using subset construction.
- **DFA Minimization:** Implements both Hopcroft's algorithm and the table-filling method.
- **Automata Diagrams:** Displays graphical state diagrams with start states, final states, and labelled transitions.
- **Transition Tables:** Displays transition tables for NFA, DFA, and minimized DFA.
- **String Simulation:** Simulates input strings step by step and displays state transitions.
- **Interactive Visualization:** Provides a play-through animation of string simulation on the automata diagram.
- **Error Detection:** Displays user-friendly errors for malformed regular expressions, including the exact error position.
- **Printable Reports:** Generates a report containing theory, construction steps, diagrams, tables, examples, and verification results.
- **Export Options:** Supports exporting diagrams in SVG, PNG, and DOT formats.

## 3. Technologies Used

| Technology | Purpose |
|---|---|
| Python 3.8+ | Core application and automata algorithms |
| HTML | Application interface |
| CSS | Interface styling |
| JavaScript | Interactive diagrams and visualization |
| Python Standard Library | Core processing and testing |

**Dependencies:** No external Python packages are required. The application uses Python's built-in standard library.

## 4. Project Structure

```text
AutomataStudio/
│
├── run.py
│   └── Main browser-based application
│
├── cli.py
│   └── Command-line interface
│
├── toalib/
│   ├── config.py
│   ├── nfa.py
│   ├── dfa.py
│   ├── minimize.py
│   └── regex_parser.py
│
├── web/
│   └── graph.js
│       └── Automata diagrams and visualization
│
├── tests/
│   └── Automated test cases
│
├── Automata_Report.html
│   └── Sample printable project report
│
└── README.md
    └── Project documentation
```

## 5. Installation and Setup

Follow these steps to run Automata Studio on your computer.

### Step 1: Install Python

Install Python version 3.8 or newer.

Download Python from:

https://www.python.org/downloads/

Verify the installation:

```powershell
python --version
```

### Step 2: Open the Project in VS Code

1. Open Visual Studio Code.
2. Select **File → Open Folder**.
3. Select the `AutomataStudio` project folder.
4. Open the integrated terminal using `Ctrl + ``.

### Step 3: Run the Application

Execute the following command:

```powershell
python run.py
```

The application will start, and your browser will open at:

```text
http://127.0.0.1:8050/
```

You can also access this address manually in your browser.

### Step 4: Stop the Application

To stop the running server, press:

```text
Ctrl + C
```

## 6. Running Through VS Code Debugger

You can also launch the application using the VS Code debugger.

1. Open the project in VS Code.
2. Press `F5`.
3. Select **Run Automata Studio**.
4. The application will start in your browser.

## 7. Command-Line Interface

Automata Studio also provides a console-based version.

### Run the Console Application

```powershell
python cli.py
```

This version prints the automata construction results and tables directly in the terminal.

### Test Multiple Strings

```powershell
python cli.py --test gnp ggnn gnx pn
```

The application evaluates the provided strings and displays their acceptance results.

## 8. Application Modules

| Module | File | Description |
|---|---|---|
| Simple NFA | `toalib/nfa.py` | Builds the epsilon-free NFA using Glushkov’s position construction |
| Subset DFA | `toalib/dfa.py` | Converts epsilon-free NFA states into DFA states using subset construction |
| DFA Minimization | `toalib/minimize.py` | Implements Hopcroft and table-filling minimization algorithms |
| Regex Parser | `toalib/regex_parser.py` | Validates expressions and provides user-friendly syntax errors |
| Configuration | `toalib/config.py` | Stores the supported regular expression and configuration |
| Graph Visualization | `web/graph.js` | Draws automata diagrams and supports diagram exports |
| String Simulation | Simulate Tab | Displays step-by-step state transitions and acceptance results |
| Theory and Code | Theory & Code Tab | Explains theoretical concepts and their implementation |
| Report Generation | Report & Export Tab | Generates printable reports containing theory, diagrams, tables, and examples |

## 9. Application Tabs

### 9.1 Simple NFA
- Displays the NFA diagram with no epsilon transitions.
- Provides the NFA transition table.
- Explains the Glushkov position construction and its nullable/firstpos/lastpos/followpos calculations.

### 9.2 Subset DFA
- Displays the converted DFA.
- Shows the NFA states contained within each DFA state.
- Provides the DFA transition table.
- Explains subset construction.

### 9.3 Minimized DFA
- Displays the minimized DFA.
- Shows before-and-after transition tables.
- Implements Hopcroft's algorithm.
- Implements the table-filling method.
- Explains the meaning of each minimized state.

### 9.4 Simulate
- Accepts input strings for testing.
- Displays state-by-state transitions.
- Shows the simulation on the automata diagram.
- Reports whether the input string is accepted or rejected.

### 9.5 Theory & Code
- Explains the theoretical concepts.
- Connects automata theory with the implementation.
- Provides a concept-to-code mapping.

### 9.6 Report & Export
- Generates a printable project report.
- Includes theoretical explanations.
- Includes automata diagrams and transition tables.
- Provides examples and verification results.
- Supports diagram exports in SVG, PNG, and DOT formats.

## 10. Error Handling and Expression Validation

The analyzer is designed specifically for the configured regular expression.

It handles two types of input errors:

**1. Malformed Regular Expressions**

Examples:

```text
(a+b
a++b
```

The application displays a friendly error message indicating the exact position of the syntax error.

**2. Unsupported Valid Expressions**

Other syntactically valid expressions are identified as unsupported because the application is configured for a single specific expression.

## 11. Testing and Verification

Automated tests are included to verify the correctness of the automata construction and minimization algorithms.

### Run All Tests

Execute:

```powershell
python -m unittest discover -s tests -v
```

### Testing Coverage

The test suite verifies:

1. Direct epsilon-free NFA construction using Glushkov position analysis.
2. Subset DFA construction.
3. DFA minimization.
4. Equivalence between the original DFA and minimized DFA.
5. Agreement between Hopcroft's algorithm and the table-filling method.
6. Acceptance and rejection of input strings.
7. Correctness against Python's built-in `re` module.
8. Error handling for malformed expressions.
9. Enforcement of the single-expression configuration.

### Exhaustive String Verification

The tests check every possible string of length 0 to 9 over the alphabet:

```text
Σ = {g, n, p}
```

They verify that the NFA, DFA, minimized DFA, and Python's regular expression implementation accept exactly the same language.

## 12. Expected Results

For the configured regular expression, the expected automata sizes are:

| Construction Stage | Expected States |
|---|---:|
| Simple NFA | 14 |
| Subset DFA | 10 |
| Minimized DFA | 6 |
| Hidden Trap State | 1 |

The application also verifies that both minimization algorithms produce equivalent partitions and that the minimized DFA recognizes the same language as the original automata.

## 13. Sample Report

A sample printable report is included in the project:

```text
Automata_Report.html
```

Open this file in a web browser to view the sample report.

## 14. Important Notes

- The application is configured for one specific regular expression.
- Other valid regular expressions are not supported.
- Python 3.8 or newer is required.
- No external Python libraries or package installations are required.
- An internet connection is not required to run the application locally after Python is installed.

## 15. Conclusion

Automata Studio provides an interactive implementation of important concepts from Theory of Automata. It demonstrates how a regular expression is converted into an epsilon-free simple NFA, transformed into a DFA, and minimized using two different algorithms.

By combining theoretical explanations, graphical diagrams, transition tables, string simulation, automated testing, and printable reports, the application provides a practical way to understand and explore finite automata.

---

**Project:** Automata Studio  
**Subject:** Theory of Automata  
**Language:** Python  
**Interface:** Browser-Based Application  
**Execution:** Localhost