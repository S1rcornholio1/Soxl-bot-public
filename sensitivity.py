"""Shift the inception year and compare opening prices with adverse in-range prices."""
from replay import replay


if __name__ == '__main__':
    for year in range(2020, 2027):
        for gaps in (True, False):
            print('Opening price improvement', gaps)
            replay('buy', str(year), gaps)
