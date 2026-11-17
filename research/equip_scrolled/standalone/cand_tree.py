"""REFERENCE (the bar): the formula the website uses today, alone: the option-value tree with r 1.5 and lam 1. No
identical copies, no move to nearby sales, no better-is-never-cheaper rule."""
N_PARAMS = 2 + 12      # r, lam, and the plain value's measured share of the clean price for each of ~12 types
DESCRIPTION = "today's tree alone (r 1.5, lam 1)"


def fit(T, train):
    return None


def predict(T, params):
    return T.F_tree
