# OptiCon - Optimization of Concentrator Placement

Application PySide6 pour visualiser des graphes de maniere interactive et optimiser le placement des concentrateurs via la resolution du probleme MDS (Minimum Dominating Set).

## Fonctionnalites

- Selection de fichiers JSON (graphe) et CSV (parametres gamma)
- Visualisation interactive avec zoom, pan et selection
- Statistiques du graphe en temps reel
- Calcul d'attenuations de signal entre tous les noeuds
- Resolution MDS via MILP pour le placement optimal de concentrateurs
- Configuration avancee des parametres de calcul et d'optimisation
- Export CSV/JSON des solutions MDS
- Controles :
  - Zoom molette ou +/-
  - Pan clic gauche ou droit
  - Selection clic simple, Ctrl+clic pour multi-selection
  - Selection rectangle Shift+drag
  - Isolation de zones
  - Reset vue touche 0
  - Effacer selection Escape

## Installation

Python 3.8+ requis.

```bash
cd "Final APP"
pip install -r requirements.txt
```

## Lancement

```bash
python run.py
```

## Workflow

1. Charger un graphe JSON
2. (Optionnel) Charger un CSV pour les parametres gamma
3. Calculer les attenuations
4. Configurer les parametres MDS (seuil attenuation, priorites, etc.)
5. Resoudre le MDS
6. Exporter les resultats

## Format JSON attendu

```json
{
  "nodes": [
    {"id": 1, "type": "200"},
    {"id": 2, "type": "310"}
  ],
  "edges": [
    {"from": 1, "to": 2, "length": 100}
  ],
  "smartnodes": [1, 2]
}
```

## Structure

```
Final APP/
  src/
    main.py
    algorithms/
      fully_generic_algorithm.py
      mds_exact.py
      node_classifier.py
      anonymization.py
    ui/
      visualization.py
      styles.py
  run.py
  requirements.txt
```

## Technologies

- PySide6 (Qt6)
- PuLP (MILP)
- NetworkX
- NumPy / SciPy
- Pandas
