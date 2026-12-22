from postroom.tri import categories as cats
from postroom.tri.decision import action_prevue


def test_categorie_a_conserver_va_dans_conserves_sans_piece_jointe(tmp_path):
    from postroom import db
    c = db.connecter(tmp_path / "t.db")
    db.migrer(c)
    toutes = cats.charger(c)
    assert toutes["a_conserver"].sort == "conserves"
    assert action_prevue(toutes["a_conserver"], a_pj=False) == "conserves"
    assert action_prevue(toutes["recu_paiement"], a_pj=False) == "suppression"
    assert action_prevue(toutes["recu_paiement"], a_pj=True) == "conserves"
    assert action_prevue(toutes["a_repondre"], a_pj=True) == "garder"
