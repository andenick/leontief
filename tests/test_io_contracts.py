"""Small, exact IO systems. No BEA key needed."""
from pathlib import Path
import runpy

import numpy as np
import pandas as pd
import pytest

IO = runpy.run_path(str(Path(__file__).parents[1] / "Technical/src/io_analysis.py"))["IOAnalyzer"]


def model():
    return IO(dict(transactions_matrix=pd.DataFrame([[20, 10], [20, 10]],
                                                     columns=["a", "b"], index=["a", "b"]),
                   total_output=pd.Series(dict(a=100, b=100)),
                   value_added=pd.Series(dict(a=60, b=80))))


def test_output_balance():
    m = model()
    L = m.calculate_leontief_inverse()
    np.testing.assert_allclose(L, np.array([[9, 1], [2, 8]]) / 7)
    np.testing.assert_allclose(L @ [70, 70], m.x)
    np.testing.assert_allclose(m.calculate_output_multipliers(), [11/7, 9/7])
    np.testing.assert_allclose(m.calculate_income_multipliers(), [1, 1])


def test_income_matches_sector_names():
    v = pd.Series(dict(b=.8, a=.6))
    np.testing.assert_allclose(model().calculate_income_multipliers(v), [1, 1])


def test_buyer_order():
    m = model()
    m.Z = m.Z[["b", "a"]]
    np.testing.assert_allclose(m.calculate_leontief_inverse(), np.array([[9, 1], [2, 8]]) / 7)


def test_well_conditioned_small_determinant():
    m = model()
    m.A = pd.DataFrame(np.eye(71) * .5)
    np.testing.assert_allclose(m.calculate_leontief_inverse(), np.eye(71) * 2)


@pytest.mark.parametrize("bad", [np.eye(2), [[1, 0]], [[1, 0], [0, np.nan]]])
def test_invalid_systems(bad):
    m = model()
    m.A = pd.DataFrame(bad)
    with pytest.raises(ValueError):
        m.calculate_leontief_inverse()


@pytest.mark.parametrize("x", [dict(a=100), dict(a=0, b=100), dict(a=-1, b=100)])
def test_invalid_output(x):
    m = model()
    m.x = pd.Series(x)
    with pytest.raises(ValueError):
        m.calculate_direct_requirements_matrix()


def test_inactive_sector():
    m = model()
    m.x["a"] = 0
    m.Z["a"] = 0
    m.Z.loc["a"] = 0
    np.testing.assert_allclose(m.calculate_leontief_inverse(), np.diag([1, 10/9]))
