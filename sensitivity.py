"""Shift the inception year and remove favorable gap pricing in separate runs."""
from replay import replay
for year in range(2020,2027):
    for gaps in (True,False):
        print('Opening price improvement',gaps)
        replay('buy',str(year),gaps)
