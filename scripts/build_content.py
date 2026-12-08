"""Source of truth for the seed content bank.

Edit sections, items, misconceptions and tasks here, then regenerate the JSON:

    pip install -r requirements-dev.txt
    python scripts/build_content.py            # writes data/datapass_content_bank.json
    python -m datapass.audit                   # then check links and structure
    node reference/make_golden.js && pytest    # and refresh the golden tests

Every item with code is executed with pandas, NumPy and matplotlib, and the script fails if the
real output does not match the answer key ("run" / "run_error" fields are kept here only).
"""
import contextlib
import io
import json
import sys
import warnings

COMPS = {
    "PY": {"name": "Python foundations", "short": "Python"},
    "WRG": {"name": "Data wrangling with pandas", "short": "Wrangling"},
    "VIZ": {"name": "Visualisation", "short": "Visualisation"},
    "MLW": {"name": "Machine learning workflow", "short": "ML workflow"},
    "EVL": {"name": "Model evaluation", "short": "Evaluation"},
}
LEVELS = {"1": "L1 Foundations", "2": "L2 Core", "3": "L3 Intermediate", "4": "L4 Advanced"}

S = lambda id, comp, level, course, title, objective, body, example, keywords: dict(
    id=id, comp=comp, level=level, course=course, title=title, objective=objective, body=body,
    example=example, keywords=keywords)

SECTIONS = [
    # ---------------- PY
    S("PY-L1-S01", "PY", 1, "Python basics", "Indexing and slicing",
      "Predict what an index or a slice returns",
      "Python counts positions from 0, so x[0] is the first element. A slice x[a:b] starts at position a and stops just before position b, so it returns b - a elements. Negative positions count from the end: x[-1] is the last element and x[-3:] the last three.",
      "x = [10, 20, 30, 40, 50]: x[1:3] is [20, 30] and x[-2:] is [40, 50].",
      ["index", "indexing", "slice", "slicing", "zero-based", "position", "negative index", "list", "string", "element", "include", "exclude", "end"]),
    S("PY-L1-S02", "PY", 1, "Python basics", "Data types and conversion",
      "Predict how Python combines values of different types",
      "The + operator adds numbers but joins strings, so \"3\" + \"4\" is \"34\". Multiplying a string by an integer repeats it. Values read from files or forms are often strings: convert them with int() or float() before doing arithmetic, and check df.dtypes in pandas.",
      "int(\"3\") + 4 is 7, but \"3\" * 2 is \"33\".",
      ["type", "dtype", "string", "strings", "str", "int", "float", "conversion", "convert", "cast", "concatenate", "astype", "numbers", "numeric", "to_numeric", "text"]),
    S("PY-L2-S03", "PY", 2, "Python basics", "Mutability, aliasing and copies",
      "Recognise when two names point to the same object",
      "Assignment never copies: after b = a, both names refer to the same list or DataFrame, so changing one changes \"the other\". Lists, dictionaries and DataFrames are mutable. When you need an independent copy, use a.copy() (or list(a)), and df.copy() in pandas.",
      "a = [1, 2]; b = a; b.append(3) leaves a equal to [1, 2, 3].",
      ["mutable", "mutability", "alias", "aliasing", "copy", "reference", "assignment", "same object", "list", "dataframe"]),
    S("PY-L2-S04", "PY", 2, "Python basics", "Functions: return versus print",
      "Distinguish a function that returns a value from one that only displays it",
      "print() shows a value on screen; return hands a value back to the caller. A function without a return statement returns None, so its result cannot be stored or reused. Functions used with pandas .apply() must return a value.",
      "def double(x): print(x * 2) displays 6 for double(3), but y = double(3) stores None.",
      ["function", "return", "print", "none", "def", "apply", "output", "result"]),
    S("PY-L3-S05", "PY", 3, "Numerical Python", "Lists versus NumPy arrays",
      "Predict element-wise behaviour of arrays and the different behaviour of lists",
      "Arithmetic on a NumPy array or a pandas Series works element by element: np.array([1, 2, 3]) * 2 is [2, 4, 6]. The same operators on a Python list mean something else: [1, 2, 3] * 2 repeats the list. Vectorised array operations are also much faster than Python loops on large data.",
      "[1, 2, 3] + [4] is [1, 2, 3, 4]; np.array([1, 2, 3]) + 4 is [5, 6, 7].",
      ["numpy", "array", "list", "element-wise", "vectorised", "vectorized", "broadcast", "loop", "series"]),
    # ---------------- WRG
    S("WRG-L1-S01", "WRG", 1, "pandas basics", "Filtering rows with boolean masks",
      "Combine conditions to filter a DataFrame",
      "df[condition] keeps the rows where the condition is True. Combine conditions with & (and) and | (or), wrapping each condition in parentheses because of operator precedence. The Python keywords and / or do not work element-wise on a Series and raise a ValueError.",
      "df[(df.age > 30) & (df.city == 'A')] keeps rows older than 30 in city A.",
      ["filter", "mask", "boolean", "pandas", "dataframe", "rows", "condition", "conditions", "and", "or", "subset", "select", "ambiguous", "truth value", "valueerror", "series"]),
    S("WRG-L2-S02", "WRG", 2, "pandas basics", "groupby and aggregation",
      "Predict the output of a grouped aggregation",
      "df.groupby('g')['x'].mean() splits rows by the values of g, computes the mean of x within each group, and returns one row per group. The number of output rows equals the number of distinct groups, not the number of input rows. Use .size() to count rows per group and .agg() for several summaries at once.",
      "Teams x and y across 5 rows: groupby('team') returns 2 rows.",
      ["groupby", "group by", "aggregate", "aggregation", "mean", "sum", "size", "agg", "pandas", "split apply combine"]),
    S("WRG-L2-S03", "WRG", 2, "Data cleaning", "Missing values",
      "Predict how summaries treat missing values and choose how to handle them",
      "pandas skips NaN by default: s.mean() averages only non-missing values, s.count() counts them and len(s) counts all rows. Filling missing values with 0 is not neutral: it pulls the mean down and changes every summary. Before filling or dropping, find out why values are missing and how many.",
      "pd.Series([10, None, 20, None, 30]).mean() is 20.0, but .fillna(0).mean() is 12.0.",
      ["missing", "nan", "na", "null", "none", "fillna", "dropna", "isna", "count", "impute", "cleaning"]),
    S("WRG-L3-S04", "WRG", 3, "Combining data", "Joins and row counts",
      "Predict the number of rows after an inner or left join",
      "A join matches rows on a key. If a key appears several times in one table, each match produces its own output row, so a join can add rows. An inner join keeps only keys found in both tables; a left join keeps every row of the left table and fills missing matches with NaN. Check key uniqueness with .duplicated() or merge(..., validate='one_to_one').",
      "Customer 1 with two orders appears twice after the join.",
      ["join", "merge", "inner", "left", "key", "rows", "duplicate", "one-to-many", "validate", "combine"]),
    S("WRG-L3-S05", "WRG", 3, "pandas basics", "loc versus iloc: labels versus positions",
      "Select rows by label or by position without confusing the two",
      ".loc selects by index label and .iloc by integer position. After sorting, filtering or setting a custom index, labels and positions no longer match. df.iloc[0] is always the first row as currently ordered; df.loc[0] is the row whose label is 0, wherever it is.",
      "s = pd.Series([10, 20, 30], index=[2, 0, 1]): s.loc[0] is 20 and s.iloc[0] is 10.",
      ["loc", "iloc", "label", "position", "index", "row", "select", "sort", "reset_index"]),
    # ---------------- VIZ
    S("VIZ-L1-S01", "VIZ", 1, "Chart choice", "Choosing a chart for the question",
      "Match the chart type to the question being asked",
      "Start from the question, not the chart. Change over time: a line chart. Comparing amounts across categories: a bar chart. The shape of one numeric variable: a histogram or box plot. The relationship between two numeric variables: a scatter plot. Pie charts only work for a few parts of one whole.",
      "Monthly revenue over three years is a line chart; revenue by region this year is a bar chart.",
      ["chart", "plot", "line", "bar", "scatter", "histogram", "pie", "choose", "visualisation", "visualization"]),
    S("VIZ-L2-S02", "VIZ", 2, "Honest charts", "Truncated axes and misleading scales",
      "Spot and fix axis choices that exaggerate differences",
      "Bar length encodes value, so a bar chart's value axis must start at zero; otherwise small differences look huge. Line charts may zoom in, but label the axis clearly. Compare the numbers themselves, not the visual impression, and prefer a dot plot when the range of interest is narrow.",
      "Bars of 96% and 98% on an axis from 95% look three times different; the real gap is 2 points.",
      ["axis", "truncated", "zero", "scale", "misleading", "exaggerate", "y-axis", "ylim", "honest"]),
    S("VIZ-L2-S03", "VIZ", 2, "Distributions", "Histograms and bin width",
      "Read a histogram and understand how bin width changes its shape",
      "A histogram groups a numeric variable into bins and shows how many values fall in each. The data do not change with the number of bins, but the picture does: too few bins hide structure, too many make noise look like signal. A bar chart, by contrast, shows separate categories.",
      "The same 1,000 delivery times look unimodal with 5 bins and spiky with 200 bins.",
      ["histogram", "bins", "bin width", "distribution", "shape", "hist", "density", "frequency"]),
    S("VIZ-L3-S04", "VIZ", 3, "Large data", "Overplotting",
      "Make large scatter plots readable",
      "With thousands of points, a scatter plot turns into a solid blob and hides where most data are. Use transparency (alpha), smaller markers, a random sample, or a 2-D density such as hexbin. More points drawn does not mean more information shown.",
      "plt.scatter(x, y, alpha=0.05, s=2) or plt.hexbin(x, y) for 1 million rows.",
      ["overplotting", "scatter", "alpha", "transparency", "hexbin", "density", "large data", "sample", "points"]),
    S("VIZ-L3-S05", "VIZ", 3, "matplotlib", "Figures, axes and subplots",
      "Use the matplotlib object interface to place plots in a grid",
      "fig, ax = plt.subplots() returns one Axes. With several panels, plt.subplots(nrows, ncols) returns an array of Axes: 1-D for a single row or column, 2-D for a grid. Plot on a specific panel with ax[i] or axes[row, col], and set titles and labels on that Axes.",
      "fig, axes = plt.subplots(2, 2); axes[1, 1].hist(x) draws in the bottom-right panel.",
      ["matplotlib", "subplots", "axes", "figure", "fig", "ax", "grid", "panel", "plt"]),
    # ---------------- MLW
    S("MLW-L2-S01", "MLW", 2, "Evaluation design", "Why we hold out a test set",
      "Explain why a model must be evaluated on data it was not trained on",
      "A model evaluated on its own training data looks better than it is, because it has already seen those examples. Split the data before modelling, train on the training set only, and use the untouched test set once at the end to estimate performance on new data.",
      "train_test_split(X, y, test_size=0.2, random_state=0), then fit on X_train only.",
      ["train", "test", "split", "train_test_split", "held-out", "holdout", "evaluate", "new data", "generalise", "generalize"]),
    S("MLW-L3-S02", "MLW", 3, "Evaluation design", "Data leakage",
      "Spot information from the test set or from the future leaking into training",
      "Leakage happens when training uses information that will not be available at prediction time, or that comes from the test set. Fitting a scaler or an imputer on all data before splitting leaks test statistics; fit preprocessing on the training set only, ideally inside a Pipeline. Features recorded after the outcome, such as a closure date when predicting churn, also leak.",
      "Split first, then scaler.fit(X_train) and scaler.transform(X_test), or use make_pipeline.",
      ["leakage", "leak", "scaler", "preprocessing", "pipeline", "fit", "transform", "split", "future", "feature"]),
    S("MLW-L3-S03", "MLW", 3, "Evaluation design", "Cross-validation",
      "Describe what k-fold cross-validation does and why it is used",
      "k-fold cross-validation splits the training data into k folds. The model is trained k times, each time tested on a different fold, so every row is used for testing exactly once. Averaging the k scores gives a more stable estimate than one split, which matters most on small datasets. It estimates performance; it does not by itself produce a better final model.",
      "5-fold cross-validation on 1,000 rows tests on 200 rows each time.",
      ["cross-validation", "cross validation", "k-fold", "fold", "cv", "cross_val_score", "estimate", "variance"]),
    S("MLW-L2-S04", "MLW", 2, "Feature engineering", "Encoding categorical variables",
      "Choose an encoding that does not invent an order between categories",
      "Most models need numbers, but coding cities as 0, 1, 2 tells a linear model that city 2 is \"twice\" city 1. For categories without a natural order, use one-hot encoding: one 0/1 column per category (pd.get_dummies or OneHotEncoder). Ordinal codes are fine for ordered categories and for tree models.",
      "A colour column with 4 categories becomes 4 one-hot columns (3 with drop_first=True).",
      ["categorical", "category", "encoding", "one-hot", "dummy", "get_dummies", "onehotencoder", "label encoding", "ordinal"]),
    S("MLW-L3-S05", "MLW", 3, "Feature engineering", "Feature scaling",
      "Know which models need scaled features and why",
      "Models based on distances or gradients (k-nearest neighbours, k-means, SVMs, regularised regression, neural networks) are sensitive to feature scales: a feature measured in large units dominates. Tree-based models split one feature at a time and are unaffected by rescaling. Standardisation does not make data normally distributed; it only shifts and rescales it.",
      "Income (0 to 200,000) dominates age (18 to 90) in a k-means distance unless both are scaled.",
      ["scaling", "scale", "standardise", "standardize", "normalise", "normalize", "standardscaler", "distance", "knn", "k-means"]),
    # ---------------- EVL
    S("EVL-L2-S01", "EVL", 2, "Model diagnosis", "Overfitting and underfitting",
      "Diagnose a model from its training and test performance",
      "Overfitting: excellent training performance but much worse test performance; the model memorised noise. Underfitting: poor performance on both, close to a trivial baseline; the model is too simple. Fix overfitting with a simpler model, regularisation, limiting depth or more data; fix underfitting with better features or a more flexible model.",
      "Training accuracy 0.99 and test accuracy 0.70: overfitting.",
      ["overfitting", "overfit", "underfitting", "underfit", "training", "test", "gap", "generalisation", "memorise", "complexity"]),
    S("EVL-L2-S02", "EVL", 2, "Classification metrics", "Accuracy and imbalanced classes",
      "Judge accuracy against the majority-class baseline",
      "When one class is rare, accuracy can be high for a model that never predicts it. Always compare with the trivial baseline that predicts the majority class every time. With 2% positives, that baseline already scores 98% accuracy while catching nothing.",
      "With 1% fraud, predicting \"not fraud\" every time gives 99% accuracy and 0% recall.",
      ["accuracy", "imbalanced", "imbalance", "rare", "majority", "baseline", "class", "fraud", "classifier"]),
    S("EVL-L3-S03", "EVL", 3, "Classification metrics", "Precision, recall and the confusion matrix",
      "Compute and interpret precision and recall from a confusion matrix",
      "Precision = TP / (TP + FP): of the cases the model flagged, the share that are real. Recall = TP / (TP + FN): of the real cases, the share the model caught. Read them from the confusion matrix and choose which matters more for the problem: missed fraud (recall) or wasted investigations (precision).",
      "TP = 40, FP = 10, FN = 20: precision 0.80, recall 0.67.",
      ["precision", "recall", "confusion matrix", "true positive", "false positive", "false negative", "f1", "sensitivity", "classifier"]),
    S("EVL-L3-S04", "EVL", 3, "Model diagnosis", "Baselines",
      "Compare a model with a simple baseline before claiming success",
      "A score means little on its own. Compare with a dummy model: predict the mean (regression) or the majority class (classification), using DummyRegressor or DummyClassifier. A model that barely beats the baseline has learned little, however good its score sounds.",
      "MAE 12.0 against a mean-predictor MAE of 12.5 is only a small improvement.",
      ["baseline", "dummy", "dummyclassifier", "dummyregressor", "benchmark", "compare", "mae", "majority", "mean prediction"]),
    S("EVL-L4-S05", "EVL", 4, "Classification metrics", "Thresholds and ROC AUC",
      "Explain the precision-recall trade-off when moving a decision threshold, and read ROC AUC",
      "A classifier outputs scores; a threshold turns them into decisions. Lowering the threshold flags more cases, which raises recall and usually lowers precision. ROC AUC summarises ranking quality over all thresholds: 0.5 is no better than random ranking and 1.0 is perfect. It is not an accuracy.",
      "Moving the fraud threshold from 0.5 to 0.2 catches more fraud and raises more false alarms.",
      ["threshold", "roc", "auc", "roc auc", "trade-off", "precision", "recall", "probability", "predict_proba", "ranking"]),
]

MISCONCEPTIONS = {
    "M-SLICE-END": ("Expects a slice to include its end position", "PY-L1-S01"),
    "M-INDEX-ONE": ("Counts positions from 1 instead of 0", "PY-L1-S01"),
    "M-STR-NUM": ("Expects strings of digits to behave like numbers", "PY-L1-S02"),
    "M-ALIAS-COPY": ("Believes assignment makes an independent copy", "PY-L2-S03"),
    "M-PRINT-RETURN": ("Confuses printing a value with returning it", "PY-L2-S04"),
    "M-LIST-VECTOR": ("Expects lists to behave element-wise like arrays", "PY-L3-S05"),
    "M-MASK-AND": ("Uses Python 'and'/'or' on pandas Series", "WRG-L1-S01"),
    "M-GROUPBY-ROWS": ("Expects groupby to keep one row per input row", "WRG-L2-S02"),
    "M-GROUPBY-AGG": ("Confuses the aggregation that is applied", "WRG-L2-S02"),
    "M-NAN-ZERO": ("Treats missing values as zero", "WRG-L2-S03"),
    "M-NAN-COUNT": ("Expects len() to skip missing values", "WRG-L2-S03"),
    "M-FILLNA-NEUTRAL": ("Believes filling missing values with 0 leaves summaries unchanged", "WRG-L2-S03"),
    "M-JOIN-ROWS": ("Expects a join to keep one row per key", "WRG-L3-S04"),
    "M-LOC-ILOC": ("Confuses index labels with positions", "WRG-L3-S05"),
    "M-CHART-FIT": ("Chooses a chart by appearance instead of by the question", "VIZ-L1-S01"),
    "M-AXIS-TRUNC": ("Reads differences from bar lengths on a truncated axis", "VIZ-L2-S02"),
    "M-HIST-BINS": ("Believes a histogram's shape is fixed by the data alone", "VIZ-L2-S03"),
    "M-HIST-BAR": ("Treats a histogram as a bar chart of categories", "VIZ-L2-S03"),
    "M-OVERPLOT": ("Believes drawing more points always shows more", "VIZ-L3-S04"),
    "M-AXES-SINGLE": ("Expects plt.subplots to return a single Axes for a grid", "VIZ-L3-S05"),
    "M-TRAIN-EVAL": ("Judges a model by its performance on training data", "MLW-L2-S01"),
    "M-LEAK": ("Misses leakage from preprocessing or future features", "MLW-L3-S02"),
    "M-CV-FOLD": ("Confuses the size of the test fold with the training part", "MLW-L3-S03"),
    "M-CV-PURPOSE": ("Believes cross-validation itself makes the model better", "MLW-L3-S03"),
    "M-LABEL-ORDER": ("Uses arbitrary integer codes for unordered categories", "MLW-L2-S04"),
    "M-SCALE-ALL": ("Believes every model is affected by feature scaling", "MLW-L3-S05"),
    "M-SCALE-NORMAL": ("Believes scaling makes data normally distributed", "MLW-L3-S05"),
    "M-FIT-DIAG": ("Misdiagnoses overfitting and underfitting", "EVL-L2-S01"),
    "M-ACC-IMBAL": ("Trusts accuracy with imbalanced classes", "EVL-L2-S02"),
    "M-BASELINE-RANDOM": ("Takes 50% as the baseline regardless of class balance", "EVL-L2-S02"),
    "M-PREC-REC": ("Swaps precision and recall", "EVL-L3-S03"),
    "M-NO-BASELINE": ("Judges a score without comparing to a baseline", "EVL-L3-S04"),
    "M-THRESH-FREE": ("Expects a threshold change to improve precision and recall together", "EVL-L4-S05"),
    "M-AUC-ACC": ("Reads ROC AUC as an accuracy", "EVL-L4-S05"),
}

O = lambda t, ok=False, mis=None: {k: v for k, v in (("t", t), ("ok", ok or None), ("mis", mis)) if v}
ITEMS = [
    # PY-L1-S01
    dict(id="PY-01", section="PY-L1-S01", role="practice", type="mcq", code="x = [10, 20, 30, 40, 50]\nprint(x[1:3])",
         stem="What does this print?", run="[20, 30]",
         options=[O("[20, 30]", True), O("[20, 30, 40]", mis="M-SLICE-END"), O("[10, 20]", mis="M-INDEX-ONE")],
         hint="Positions start at 0 and the slice stops before its end."),
    dict(id="PY-02", section="PY-L1-S01", role="transfer", type="mcq", code="name = 'pandas'\nprint(name[-3:], name[0])",
         stem="What does this print?", run="das p",
         options=[O("das p", True), O("das a", mis="M-INDEX-ONE"), O("ndas p", mis="M-SLICE-END")]),
    # PY-L1-S02
    dict(id="PY-03", section="PY-L1-S02", role="practice", type="mcq", code="a = '3'\nb = '4'\nprint(a + b)",
         stem="What does this print?", run="34",
         options=[O("34", True), O("7", mis="M-STR-NUM"), O("An error", mis="M-STR-NUM")],
         hint="Check the types of a and b."),
    dict(id="PY-04", section="PY-L1-S02", role="transfer", type="mcq", code="price = '12'\nprint(int(price) * 2, price * 2)",
         stem="What does this print?", run="24 1212",
         options=[O("24 1212", True), O("24 24", mis="M-STR-NUM"), O("1212 1212", mis="M-STR-NUM")]),
    # PY-L2-S03
    dict(id="PY-05", section="PY-L2-S03", role="practice", type="mcq", code="a = [1, 2]\nb = a\nb.append(3)\nprint(a)",
         stem="What does this print?", run="[1, 2, 3]",
         options=[O("[1, 2, 3]", True), O("[1, 2]", mis="M-ALIAS-COPY"), O("[3]", mis="M-ALIAS-COPY")],
         hint="Does b = a create a new list?"),
    dict(id="PY-06", section="PY-L2-S03", role="transfer", type="mcq",
         code="raw = pd.DataFrame({'price': [10, 20]})\nclean = raw\nclean['price'] = clean['price'] * 2\nprint(raw['price'].tolist())",
         stem="What does this print?", run="[20, 40]",
         options=[O("[20, 40]", True), O("[10, 20]", mis="M-ALIAS-COPY"), O("An error", mis="M-ALIAS-COPY")]),
    # PY-L2-S04
    dict(id="PY-07", section="PY-L2-S04", role="practice", type="mcq", code="def double(x):\n    print(x * 2)\n\ny = double(3)\nprint(y)",
         stem="What does this print?", run="6\nNone",
         options=[O("6, then None", True), O("6, then 6", mis="M-PRINT-RETURN"), O("Only 6", mis="M-PRINT-RETURN")],
         hint="What does a function without return give back?"),
    dict(id="PY-08", section="PY-L2-S04", role="transfer", type="mcq",
         code="def to_euros(x):\n    x * 0.9\n\ndf = pd.DataFrame({'usd': [10, 20]})\ndf['eur'] = df['usd'].apply(to_euros)\nprint(df['eur'].tolist())",
         stem="What does this print?", run="[None, None]",
         options=[O("[None, None]", True), O("[9.0, 18.0]", mis="M-PRINT-RETURN"), O("[10, 20]", mis="M-PRINT-RETURN")]),
    # PY-L3-S05
    dict(id="PY-09", section="PY-L3-S05", role="practice", type="mcq", code="print([1, 2, 3] * 2)",
         stem="What does this print?", run="[1, 2, 3, 1, 2, 3]",
         options=[O("[1, 2, 3, 1, 2, 3]", True), O("[2, 4, 6]", mis="M-LIST-VECTOR"), O("An error", mis="M-LIST-VECTOR")],
         hint="This is a Python list, not a NumPy array."),
    dict(id="PY-10", section="PY-L3-S05", role="transfer", type="mcq", code="prices = np.array([10, 20, 30])\nprint(prices + 5)",
         stem="What does this print?", run="[15 25 35]",
         options=[O("[15 25 35]", True), O("[10 20 30 5]", mis="M-LIST-VECTOR"), O("An error", mis="M-LIST-VECTOR")]),
    # WRG-L1-S01
    dict(id="WRG-01", section="WRG-L1-S01", role="practice", type="num",
         code="df = pd.DataFrame({'age': [25, 40, 35, 50],\n                   'city': ['A', 'B', 'A', 'B']})\nprint(len(df[(df.age > 30) & (df.city == 'A')]))",
         stem="What does this print?", answer=1, tol=0.01, wrong=[{"v": 4, "mis": "M-MASK-AND"}, {"v": 3, "mis": "M-MASK-AND"}],
         run="1", hint="Keep rows where both conditions are True."),
    dict(id="WRG-02", section="WRG-L1-S01", role="transfer", type="mcq", code="sales[sales.amount > 100 and sales.region == 'EU']",
         stem="What happens when this line runs on a pandas DataFrame?", run_error="ValueError",
         setup="sales = pd.DataFrame({'amount': [50, 150], 'region': ['EU', 'US']})",
         options=[O("It raises a ValueError (the truth value of a Series is ambiguous)", True),
                  O("It returns the same rows as using &", mis="M-MASK-AND"), O("It returns rows matching either condition", mis="M-MASK-AND")]),
    # WRG-L2-S02
    dict(id="WRG-03", section="WRG-L2-S02", role="practice", type="mcq",
         code="df = pd.DataFrame({'team': ['x', 'y', 'x', 'y', 'x'],\n                   'pts': [3, 5, 7, 1, 2]})\nprint(df.groupby('team')['pts'].mean().to_dict())",
         stem="What does this print?", run="{'x': 4.0, 'y': 3.0}",
         options=[O("{'x': 4.0, 'y': 3.0}", True), O("{'x': 12, 'y': 6}", mis="M-GROUPBY-AGG"), O("Five values, each 3.6", mis="M-GROUPBY-ROWS")],
         hint="One output row per team."),
    dict(id="WRG-04", section="WRG-L2-S02", role="transfer", type="num",
         code="orders = pd.DataFrame({'store': ['N', 'S', 'N', 'E', 'S', 'N'],\n                       'total': [20, 35, 15, 50, 10, 5]})\nout = orders.groupby('store')['total'].sum()\nprint(len(out))",
         stem="What does this print?", answer=3, tol=0.01, wrong=[{"v": 6, "mis": "M-GROUPBY-ROWS"}], run="3"),
    # WRG-L2-S03
    dict(id="WRG-05", section="WRG-L2-S03", role="practice", type="mcq",
         code="s = pd.Series([10, None, 20, None, 30])\nprint(s.mean(), len(s), s.count())",
         stem="What does this print?", run="20.0 5 3",
         options=[O("20.0 5 3", True), O("12.0 5 5", mis="M-NAN-ZERO"), O("20.0 3 3", mis="M-NAN-COUNT")],
         hint="pandas skips NaN in mean() and count(), but len() counts every row."),
    dict(id="WRG-06", section="WRG-L2-S03", role="transfer", type="num",
         code="income = pd.Series([40, None, 50, None, 60])\nprint(income.fillna(0).mean())",
         stem="What does this print?", answer=30, tol=0.01, wrong=[{"v": 50, "mis": "M-FILLNA-NEUTRAL"}], run="30.0"),
    # WRG-L3-S04
    dict(id="WRG-07", section="WRG-L3-S04", role="practice", type="num",
         code="customers = pd.DataFrame({'id': [1, 2, 3]})\norders = pd.DataFrame({'id': [1, 1, 2, 4]})\nprint(len(pd.merge(customers, orders, on='id', how='inner')))",
         stem="What does this print?", answer=3, tol=0.01, wrong=[{"v": 2, "mis": "M-JOIN-ROWS"}, {"v": 4, "mis": "M-JOIN-ROWS"}],
         run="3", hint="Customer 1 matches two orders."),
    dict(id="WRG-08", section="WRG-L3-S04", role="transfer", type="num",
         code="students = pd.DataFrame({'sid': [1, 2, 3]})\nclubs = pd.DataFrame({'sid': [1, 1, 2, 4]})\nprint(len(students.merge(clubs, on='sid', how='left')))",
         stem="What does this print?", answer=4, tol=0.01, wrong=[{"v": 3, "mis": "M-JOIN-ROWS"}], run="4"),
    # WRG-L3-S05
    dict(id="WRG-09", section="WRG-L3-S05", role="practice", type="mcq",
         code="s = pd.Series([10, 20, 30], index=[2, 0, 1])\nprint(s.loc[0], s.iloc[0])",
         stem="What does this print?", run="20 10",
         options=[O("20 10", True), O("10 10", mis="M-LOC-ILOC"), O("10 20", mis="M-LOC-ILOC")],
         hint=".loc uses labels, .iloc uses positions."),
    dict(id="WRG-10", section="WRG-L3-S05", role="transfer", type="mcq",
         code="scores = pd.DataFrame({'score': [70, 55, 90]})\nscores = scores.sort_values('score')\nprint(scores.iloc[0]['score'], scores.loc[0]['score'])",
         stem="What does this print?", run="55 70",
         options=[O("55 70", True), O("55 55", mis="M-LOC-ILOC"), O("70 70", mis="M-LOC-ILOC")]),
    # VIZ-L1-S01
    dict(id="VIZ-01", section="VIZ-L1-S01", role="practice", type="mcq",
         stem="A manager asks how monthly revenue has changed over the last three years. Which chart answers that best?",
         options=[O("A line chart of revenue by month", True), O("A pie chart with one slice per month", mis="M-CHART-FIT"), O("A histogram of monthly revenue", mis="M-CHART-FIT")],
         hint="The question is about change over time."),
    dict(id="VIZ-02", section="VIZ-L1-S01", role="transfer", type="mcq",
         stem="An analyst wants to see whether stores that spend more on advertising sell more, across 200 stores. Which chart fits?",
         options=[O("A scatter plot of ad spend against sales", True), O("A bar chart of sales for each store", mis="M-CHART-FIT"), O("A line chart of sales by store name", mis="M-CHART-FIT")]),
    # VIZ-L2-S02
    dict(id="VIZ-03", section="VIZ-L2-S02", role="practice", type="mcq",
         stem="A bar chart shows satisfaction of 96% for product A and 98% for product B, with the y-axis running from 95% to 99%. B's bar looks three times taller. What is the real difference?",
         options=[O("2 percentage points", True), O("B is about three times as satisfying as A", mis="M-AXIS-TRUNC"), O("About 50% higher for B", mis="M-AXIS-TRUNC")],
         hint="Read the numbers, not the bar lengths."),
    dict(id="VIZ-04", section="VIZ-L2-S02", role="transfer", type="mcq",
         stem="A dashboard shows bar charts of conversion rates with axes that start at different values on each chart. What is the best fix?",
         options=[O("Start every bar chart's axis at zero, or switch to dot plots with labelled values", True),
                  O("Keep the axes as they are: zooming in shows the differences better", mis="M-AXIS-TRUNC"), O("Use 3-D bars so the differences are easier to see", mis="M-AXIS-TRUNC")]),
    # VIZ-L2-S03
    dict(id="VIZ-05", section="VIZ-L2-S03", role="practice", type="mcq",
         stem="Two histograms of the same 1,000 delivery times look different: one smooth with one peak, one spiky with many peaks. What is the most likely reason?",
         options=[O("They use different numbers of bins", True), O("The data must have changed between the two plots", mis="M-HIST-BINS"), O("One of them is plotting the wrong column", mis="M-HIST-BINS")],
         hint="What choice does a histogram make for you?"),
    dict(id="VIZ-06", section="VIZ-L2-S03", role="transfer", type="mcq",
         stem="You want to show the distribution of 5,000 house prices. Which plot fits?",
         options=[O("A histogram of prices", True), O("A bar chart with one bar per house", mis="M-HIST-BAR"), O("A pie chart of prices", mis="M-CHART-FIT")]),
    # VIZ-L3-S04
    dict(id="VIZ-07", section="VIZ-L3-S04", role="practice", type="mcq",
         stem="A scatter plot of 1 million taxi trips (distance against fare) is a solid block of colour. What should you do?",
         options=[O("Add transparency or use a 2-D density plot such as hexbin", True), O("Nothing: more points show more information", mis="M-OVERPLOT"), O("Make the markers larger so each point is visible", mis="M-OVERPLOT")],
         hint="Where are most of the points?"),
    dict(id="VIZ-08", section="VIZ-L3-S04", role="transfer", type="mcq",
         stem="Plotting 500,000 sensor readings with plt.scatter is slow and unreadable. Which approach keeps the overall pattern honest?",
         options=[O("Plot a random sample of a few thousand points, with alpha", True), O("Plot only the 1,000 largest readings", mis="M-OVERPLOT"), O("Plot all points with bigger markers", mis="M-OVERPLOT")]),
    # VIZ-L3-S05
    dict(id="VIZ-09", section="VIZ-L3-S05", role="practice", type="mcq", code="fig, ax = plt.subplots(1, 2)\nprint(type(ax).__name__, len(ax))",
         stem="What does this print?", run="ndarray 2",
         options=[O("ndarray 2", True), O("Axes 1", mis="M-AXES-SINGLE"), O("An error", mis="M-AXES-SINGLE")],
         hint="One row, two columns of panels."),
    dict(id="VIZ-10", section="VIZ-L3-S05", role="transfer", type="mcq",
         code="fig, axes = plt.subplots(2, 2)", stem="How do you draw a histogram of x in the bottom-right panel?",
         options=[O("axes[1, 1].hist(x)", True), O("axes.hist(x)", mis="M-AXES-SINGLE"), O("axes[4].hist(x)", mis="M-AXES-SINGLE")]),
    # MLW-L2-S01
    dict(id="MLW-01", section="MLW-L2-S01", role="practice", type="mcq",
         stem="A student trains a model on all 2,000 rows and reports its accuracy on those same 2,000 rows. What is the problem?",
         options=[O("The score is optimistic: the model is tested on examples it has already seen", True),
                  O("None: more evaluation data always gives a better estimate", mis="M-TRAIN-EVAL"), O("Only that 2,000 rows is too small to train", mis="M-TRAIN-EVAL")],
         hint="What does the score need to estimate?"),
    dict(id="MLW-02", section="MLW-L2-S01", role="transfer", type="mcq",
         stem="Why do data scientists evaluate a churn model on customers it was not trained on?",
         options=[O("To estimate how well it will predict for new customers", True), O("Because training data always gives the most honest score", mis="M-TRAIN-EVAL"), O("To make training faster", mis="M-TRAIN-EVAL")]),
    # MLW-L3-S02
    dict(id="MLW-03", section="MLW-L3-S02", role="practice", type="mcq",
         code="scaler = StandardScaler().fit(X)\nX_scaled = scaler.transform(X)\nX_train, X_test, y_train, y_test = train_test_split(X_scaled, y)",
         stem="What is wrong with this workflow?",
         options=[O("The scaler saw the test rows, so test statistics leak into training", True), O("Nothing: scaling does not use the labels", mis="M-LEAK"), O("Only that the split should not be random", mis="M-LEAK")],
         hint="Which rows did fit() see?"),
    dict(id="MLW-04", section="MLW-L3-S02", role="transfer", type="mcq",
         stem="A churn model uses the feature 'account_closed_date' and reaches 99% test accuracy. What is the most likely issue?",
         options=[O("Leakage: the feature is only known after the customer has churned", True), O("None: the feature is simply very predictive", mis="M-LEAK"), O("Overfitting to the training set", mis="M-FIT-DIAG")]),
    # MLW-L3-S03
    dict(id="MLW-05", section="MLW-L3-S03", role="practice", type="num",
         stem="You run 5-fold cross-validation on 1,000 rows. How many rows are in the test fold each time?",
         answer=200, tol=0.001, wrong=[{"v": 800, "mis": "M-CV-FOLD"}, {"v": 1000, "mis": "M-CV-FOLD"}],
         hint="The data are split into 5 equal parts."),
    dict(id="MLW-06", section="MLW-L3-S03", role="transfer", type="mcq",
         stem="With only 300 rows, why use 10-fold cross-validation rather than a single 80/20 split to compare two models?",
         options=[O("Its averaged score depends less on which rows happened to land in one test set", True),
                  O("It trains a more accurate final model", mis="M-CV-PURPOSE"), O("It removes the need for a final test set in every case", mis="M-CV-PURPOSE")]),
    # MLW-L2-S04
    dict(id="MLW-07", section="MLW-L2-S04", role="practice", type="mcq",
         stem="For a linear regression, a team codes the city column as Paris = 0, Lyon = 1, Lille = 2. What is the problem?",
         options=[O("The model treats Lille as 'twice' Lyon: it invents an order and distances between cities", True),
                  O("None: any numbers work as long as each city has its own code", mis="M-LABEL-ORDER"), O("Only that the codes should start at 1", mis="M-LABEL-ORDER")],
         hint="What does a linear model do with a number?"),
    dict(id="MLW-08", section="MLW-L2-S04", role="transfer", type="num",
         code="cars = pd.DataFrame({'colour': ['red', 'blue', 'green', 'black', 'red']})\nprint(pd.get_dummies(cars['colour']).shape[1])",
         stem="What does this print?", answer=4, tol=0.001, wrong=[{"v": 1, "mis": "M-LABEL-ORDER"}, {"v": 5, "mis": "M-LABEL-ORDER"}], run="4"),
    # MLW-L3-S05
    dict(id="MLW-09", section="MLW-L3-S05", role="practice", type="mcq",
         stem="A feature is converted from metres to kilometres. Which model's predictions can change?",
         options=[O("k-nearest neighbours", True), O("A decision tree", mis="M-SCALE-ALL"), O("A random forest", mis="M-SCALE-ALL")],
         hint="Which model compares distances across features?"),
    dict(id="MLW-10", section="MLW-L3-S05", role="transfer", type="mcq",
         stem="Before running k-means on customers' income (0 to 200,000) and age (18 to 90), an analyst standardises both columns. Why?",
         options=[O("Otherwise income dominates the distances and age is almost ignored", True), O("To make both columns normally distributed", mis="M-SCALE-NORMAL"), O("Because every model needs scaled features", mis="M-SCALE-ALL")]),
    # EVL-L2-S01
    dict(id="EVL-01", section="EVL-L2-S01", role="practice", type="mcq",
         stem="A classifier scores 99% accuracy on its training data and 70% on a held-out test set. What is the best diagnosis?",
         options=[O("It is overfitting", True), O("It is an excellent model: 99% accuracy", mis="M-TRAIN-EVAL"), O("It is underfitting", mis="M-FIT-DIAG")],
         hint="Compare training and test performance."),
    dict(id="EVL-02", section="EVL-L2-S01", role="transfer", type="mcq",
         stem="A model scores 61% on training data and 60% on test data; always predicting the majority class scores 59%. What is the best diagnosis?",
         options=[O("Underfitting: it barely beats the baseline on either set", True), O("Overfitting", mis="M-FIT-DIAG"), O("A good model: training and test scores are close", mis="M-NO-BASELINE")]),
    # EVL-L2-S02
    dict(id="EVL-03", section="EVL-L2-S02", role="practice", type="mcq",
         stem="Fraud is 1% of transactions. A model predicts 'not fraud' for every transaction and reaches 99% accuracy. What is the problem?",
         options=[O("It catches no fraud at all: its recall is 0%", True), O("None: 99% accuracy is excellent", mis="M-ACC-IMBAL"), O("Its precision is 99%, so it raises too many alarms", mis="M-PREC-REC")],
         hint="Compare with always predicting the majority class."),
    dict(id="EVL-04", section="EVL-L2-S02", role="transfer", type="num",
         stem="In a churn dataset, 4% of customers churn. What accuracy (in %) does a model get by always predicting 'no churn'?",
         answer=96, tol=0.001, wrong=[{"v": 50, "mis": "M-BASELINE-RANDOM"}, {"v": 4, "mis": "M-ACC-IMBAL"}]),
    # EVL-L3-S03
    dict(id="EVL-05", section="EVL-L3-S03", role="practice", type="num",
         stem="A spam detector has TP = 40, FP = 10 and FN = 20. What is its precision? (decimal)",
         answer=0.8, tol=0.005, wrong=[{"v": 0.667, "tol": 0.005, "mis": "M-PREC-REC"}],
         hint="Precision = TP / (TP + FP)."),
    dict(id="EVL-06", section="EVL-L3-S03", role="transfer", type="num",
         stem="A disease screening model has TP = 30, FP = 5 and FN = 70. What is its recall? (decimal)",
         answer=0.3, tol=0.005, wrong=[{"v": 0.857, "tol": 0.005, "mis": "M-PREC-REC"}]),
    # EVL-L3-S04
    dict(id="EVL-07", section="EVL-L3-S04", role="practice", type="mcq",
         stem="A house-price model has a mean absolute error of 12,000 euros. Predicting the average price for every house gives 12,500 euros. What is the fairest summary?",
         options=[O("The model is only slightly better than a trivial baseline", True), O("The model is accurate, since 12,000 is small for house prices", mis="M-NO-BASELINE"), O("The model is worse than the baseline", mis="M-NO-BASELINE")],
         hint="Compare with the simplest possible prediction."),
    dict(id="EVL-08", section="EVL-L3-S04", role="transfer", type="mcq",
         stem="A sentiment classifier reaches 85% accuracy on reviews, 84% of which are positive. What should the team conclude?",
         options=[O("It barely beats always predicting 'positive'; check recall on negative reviews", True), O("85% is a strong result for sentiment analysis", mis="M-NO-BASELINE"), O("It is better than chance, which is 50%", mis="M-BASELINE-RANDOM")]),
    # EVL-L4-S05
    dict(id="EVL-09", section="EVL-L4-S05", role="practice", type="mcq",
         stem="A fraud model's decision threshold is lowered from 0.5 to 0.2. What usually happens?",
         options=[O("Recall rises and precision falls", True), O("Precision and recall both rise", mis="M-THRESH-FREE"), O("Nothing changes: the model is the same", mis="M-THRESH-FREE")],
         hint="More transactions get flagged."),
    dict(id="EVL-10", section="EVL-L4-S05", role="transfer", type="mcq",
         stem="A model has ROC AUC = 0.5 on the test set. What does this mean?",
         options=[O("It ranks positives above negatives no better than chance", True), O("It is correct on 50% of cases", mis="M-AUC-ACC"), O("It finds half of the positive cases", mis="M-AUC-ACC")]),
]

TASKS = [
    dict(id="T1", comp="WRG", level=3, title="A join that added rows",
         output="orders has 1,000 rows. After orders.merge(customers, on='customer_id'), the result has 1,240 rows.",
         prompt="Explain to a colleague why this happened and how to check it, in 2 to 4 sentences.",
         elements=[
             dict(label="Names duplicated keys in customers", re=r"duplicat|more than once|repeated|several rows|multiple rows|not unique", section="WRG-L3-S04"),
             dict(label="Explains that each match creates a row (one-to-many)", re=r"each match|one-to-many|one to many|matches|for every", section="WRG-L3-S04"),
             dict(label="Gives a way to check", re=r"duplicated|value_counts|validate|nunique|drop_duplicates|is_unique", section="WRG-L3-S04"),
             dict(label="Mentions the consequence for totals", re=r"double|inflat|overcount|over-count|totals|sum", section="WRG-L2-S02")],
         misconceptions=[dict(re=r"bug in pandas|pandas (is )?broken|merge (is )?broken|merge is wrong", mis="M-JOIN-ROWS")]),
    dict(id="T2", comp="MLW", level=3, title="A leaking preprocessing step",
         output="scaler = StandardScaler().fit(X); X = scaler.transform(X); X_train, X_test, y_train, y_test = train_test_split(X, y); model.fit(X_train, y_train) -> test accuracy 0.93",
         prompt="Explain to the team what is wrong and how to fix it, in 2 to 4 sentences.",
         elements=[
             dict(label="Says the scaler was fitted on all data before the split", re=r"all (the )?data|whole (data)?set|entire|before (the )?split", section="MLW-L3-S02"),
             dict(label="Names leakage of test information", re=r"leak|test (set )?(information|statistics|data)|saw the test", section="MLW-L3-S02"),
             dict(label="Gives the fix", re=r"pipeline|fit (it )?on (the )?train|after (the )?split|split first", section="MLW-L3-S02"),
             dict(label="Says the score is too optimistic", re=r"optimistic|overestimat|too high|inflated|biased", section="MLW-L2-S01")],
         misconceptions=[dict(re=r"(no|not a) problem|is fine|doesn.?t use (the )?labels|does not use (the )?labels", mis="M-LEAK")]),
    dict(id="T3", comp="EVL", level=3, title="A fraud classifier report",
         output="Fraud classifier on the test set (2% of transactions are fraud): accuracy 0.96, precision 0.50, recall 0.30",
         prompt="Advise the risk team on this model, in 2 to 4 sentences.",
         elements=[
             dict(label="Notes the class imbalance or the 98% baseline", re=r"imbalan|rare|2\s*%|baseline|98", section="EVL-L2-S02"),
             dict(label="Explains recall (70% of fraud missed)", re=r"recall|miss|70\s*%|30\s*%|caught|catch", section="EVL-L3-S03"),
             dict(label="Explains precision (half the alerts are false)", re=r"precision|half|50\s*%|false alarm|false positive", section="EVL-L3-S03"),
             dict(label="Says accuracy is misleading here", re=r"mislead|not (a )?good (measure|metric)|not enough|accuracy (alone|is not)|deceptive|worse than", section="EVL-L2-S02")],
         misconceptions=[dict(re=r"(great|excellent|very good|strong) (model|performance|accuracy)", mis="M-ACC-IMBAL")]),
    dict(id="T4", comp="VIZ", level=2, title="A chart that exaggerates",
         output="Bar chart: satisfaction 96% (product A) and 98% (product B); y-axis from 95% to 99%; B's bar looks three times taller.",
         prompt="Explain to the marketing manager what the chart really shows, in 2 to 4 sentences.",
         elements=[
             dict(label="States the real difference is small (2 points)", re=r"2 (percentage )?points|two points|2\s*%|small|slight", section="VIZ-L2-S02"),
             dict(label="Points to the axis not starting at zero", re=r"axis|start(s)? at 95|zero|truncat", section="VIZ-L2-S02"),
             dict(label="Says the bars exaggerate the gap", re=r"exaggerat|mislead|look(s)? (much |three times )?(bigger|larger|taller)|distort", section="VIZ-L2-S02"),
             dict(label="Suggests a fix", re=r"start (it |the axis )?at zero|from zero|dot plot|label|table", section="VIZ-L2-S02")],
         misconceptions=[dict(re=r"(three|3) times (better|higher|more|as)", mis="M-AXIS-TRUNC")]),
    dict(id="T5", comp="WRG", level=2, title="Filling missing incomes with zero",
         output="df['income'].mean() = 42,000 (30% of values missing). After df['income'] = df['income'].fillna(0), the mean is 29,400.",
         prompt="Explain to your manager why the two means differ and what to do, in 2 to 4 sentences.",
         elements=[
             dict(label="Says pandas skipped the missing values at first", re=r"skip|ignor|exclud|non-missing|only (the )?(known|available)", section="WRG-L2-S03"),
             dict(label="Says filling with 0 pulls the mean down", re=r"(zero|0)[^.]*(lower|bias|pull|drag|reduc)|(lower|bias|pull|drag|reduc)[^.]*(zero|0)", section="WRG-L2-S03"),
             dict(label="Mentions how much is missing (30%)", re=r"30", section="WRG-L2-S03"),
             dict(label="Suggests a better approach", re=r"median|imput|indicator|drop|investigat|why (they are|values are|it is) missing", section="WRG-L2-S03")],
         misconceptions=[dict(re=r"29,?400 is (the )?(correct|true|real|right)", mis="M-FILLNA-NEUTRAL")]),
    dict(id="T6", comp="EVL", level=2, title="A perfect training score",
         output="DecisionTreeClassifier(max_depth=None): training accuracy 1.00, test accuracy 0.71",
         prompt="Explain to a classmate what these numbers mean and what to try next, in 2 to 4 sentences.",
         elements=[
             dict(label="Names overfitting", re=r"overfit|over-fit|memori", section="EVL-L2-S01"),
             dict(label="Points to the train-test gap", re=r"gap|1\.00|0\.71|difference|much lower", section="EVL-L2-S01"),
             dict(label="Gives a fix", re=r"max_depth|depth|prun|regulari|simpler|cross-valid|more data|min_samples", section="EVL-L2-S01"),
             dict(label="Refers to performance on new data", re=r"new|unseen|generali", section="MLW-L2-S01")],
         misconceptions=[dict(re=r"(great|excellent|perfect) (model|classifier|result)", mis="M-TRAIN-EVAL")]),
]

SYNONYMS = {
    "df": ["dataframe", "pandas"], "dataframes": ["dataframe"], "pd": ["pandas"], "np": ["numpy"],
    "nan": ["missing"], "na": ["missing"], "null": ["missing"], "nulls": ["missing"], "merge": ["join"], "join": ["merge"],
    "joins": ["join", "merge"], "leak": ["leakage"], "leaking": ["leakage"], "overfit": ["overfitting"],
    "overfits": ["overfitting"], "cv": ["cross-validation"], "kfold": ["k-fold", "cross-validation"],
    "sklearn": ["scikit-learn"], "plt": ["matplotlib"], "graph": ["chart", "plot"], "graphs": ["chart", "plot"],
    "charts": ["chart"], "plots": ["plot"], "axes": ["axis"], "onehot": ["one-hot"], "dummies": ["dummy", "one-hot"],
    "imbalanced": ["imbalance"], "auc": ["roc"], "threshold": ["threshold"], "copy": ["copy", "alias"],
    "slicing": ["slice"], "indexing": ["index"], "groupby": ["group"], "standardize": ["scaling"],
    "normalize": ["scaling"], "normalise": ["scaling"], "standardise": ["scaling"], "bins": ["bin", "histogram"],
}


def build():
    items = []
    for it in ITEMS:
        it = {k: v for k, v in it.items() if k not in ("run", "run_error", "setup")}
        items.append(it)
    mis = {k: {"label": v[0], "section": v[1]} for k, v in MISCONCEPTIONS.items()}
    return {"COMPS": COMPS, "LEVELS": LEVELS, "SECTIONS": SECTIONS, "MISCONCEPTIONS": mis,
            "ITEMS": items, "TASKS": TASKS, "SYNONYMS": SYNONYMS}


def verify():
    import matplotlib
    matplotlib.use("Agg")
    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt
    ok = True
    for it in ITEMS:
        if "code" not in it or ("run" not in it and "run_error" not in it):
            continue
        env = {"pd": pd, "np": np, "plt": plt}
        buf = io.StringIO()
        try:
            with warnings.catch_warnings(), contextlib.redirect_stdout(buf):
                warnings.simplefilter("ignore")
                if it.get("setup"):
                    exec(it["setup"], env)
                exec(it["code"], env)
            got, err = buf.getvalue().strip(), None
        except Exception as e:
            got, err = buf.getvalue().strip(), type(e).__name__
        if "run_error" in it:
            good = err == it["run_error"]
        else:
            good = err is None and got == it["run"]
            # the key must match what actually ran
            key = (next(o["t"] for o in it["options"] if o.get("ok")) if it["type"] == "mcq" else None)
            if it["type"] == "num":
                good = good and abs(float(got) - it["answer"]) < 1e-9
            elif it["id"] != "PY-07":
                good = good and key == it["run"]
        print(("OK  " if good else "FAIL"), it["id"], repr(got), err or "")
        ok &= good
    plt.close("all")
    return ok


if __name__ == "__main__":
    good = verify()
    bank = build()
    out = sys.argv[1] if len(sys.argv) > 1 else str(__import__("pathlib").Path(__file__).resolve().parent.parent / "data" / "datapass_content_bank.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(bank, f, indent=1, ensure_ascii=False)
    print(len(bank["SECTIONS"]), "sections,", len(bank["ITEMS"]), "items,", len(bank["MISCONCEPTIONS"]), "misconceptions,",
          len(bank["TASKS"]), "tasks ->", out)
    sys.exit(0 if good else 1)
