# Suriname Rainfall Dashboard

Streamlit-dashboard voor CHIRPS dagneerslag boven Suriname. De app maakt:

- regenduurlijnen, wiskundig gedownschaald van 24 uur naar 1-24 uur
- IDF-curves voor T = 1, 2, 5, 10, 25, 50 en 100 jaar
- GEV-CDF grafieken voor 1-, 2-, 3- en 7-daagse sommen
- 5 jaar forecast met ARIMA of SARIMA
- aanpasbare grafiektitels via de GUI
- PNG-downloads van de grafieken

De grote NetCDF- en shapefile-data worden niet in GitHub opgeslagen. Gebruik lokale paden of upload bestanden in de app.

## Lokale standaarddata

De app gebruikt standaard deze paden als ze bestaan:

```text
D:\data\netCDF4_landelijk data\Suriname_daily_rainfall1982_2025.nc
C:\Users\rites\OneDrive\Desktop\shapefiles\DistrictenSHP\DistriktenSuriname.shp
```

## Installatie

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run app.py
```

## Methode

1. De CHIRPS dagdata worden ruimtelijk gemiddeld over heel Suriname of over een gekozen district.
2. Jaarmaxima worden berekend voor rolling sums van 1, 2, 3 en 7 dagen.
3. Voor extreme waarden wordt een GEV-verdeling gefit met `scipy.stats.genextreme`.
4. 24-uurs return depths worden naar 1-24 uur gedownschaald met:

```text
P(t) = P(24h) * (t / 24)^n
I(t) = P(t) / t
```

waar `n` in de GUI instelbaar is. De standaardwaarde is 0.33.

Let op: een return period van exact 1 jaar is statistisch gevoelig bij GEV-return levels. De app gebruikt daarvoor een conservatieve benadering op basis van de laagste betrouwbare non-exceedance probability uit de beschikbare jaarreeks.

## Forecast

De forecast wordt gemaakt op maandtotalen. Dat is robuuster en sneller dan een dagelijks model over 1982-2025. De app toont zowel de maandelijkse verwachting als de geaggregeerde jaartotalen voor de komende 5 jaar.
