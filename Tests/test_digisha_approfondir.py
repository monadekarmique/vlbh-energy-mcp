"""« Approfondir » comme WhatsApp : la bulle citée par ses deux premières lignes est donnée en entier (digisha, 15.12.2026).

Patrick, 15.12.2026 : « je veux aussi changer la forme d'approfondir comme whatsapp, je veux citer les deux prmeières lignes de
la bulle que je désire approfondir »."""
from routers import digisha as dg
from routers import digisha_approfondir as ap

LONGUE = ("**Le Gui de la lignée maternelle**\n\nIl se lit sur le Rein (KI3), à 47 % de lumière.\n"
          "Troisième ligne : ce qui le nourrit.\nQuatrième ligne, jamais citée.")


def _tours(*dernier, avant=None):
    avant = avant if avant is not None else [
        {"role": "user", "content": "Que vois-tu sur le Rein ?", "heure": "10h30"},
        {"role": "assistant", "content": LONGUE, "heure": "10h31"},
        {"role": "user", "content": "Merci", "heure": "10h33"},
        {"role": "assistant", "content": "Avec plaisir.", "heure": "10h34"},
    ]
    return [dg.ChatTurn(**t) for t in avant] + [dg.ChatTurn(role="user", content=d) for d in dernier]


CITE = "↳ DiGiSha · 10h31\n« Le Gui de la lignée maternelle\nIl se lit sur le Rein (KI3), à 47 % de lumière… »\n\nPourquoi KI3 ?"


def test_le_debut_whatsapp_se_lit():
    c = ap.citation(CITE)
    assert c == {"qui": "DiGiSha", "role": "assistant", "heure": "10h31",
                 "lignes": ["Le Gui de la lignée maternelle", "Il se lit sur le Rein (KI3), à 47 % de lumière…"]}
    assert ap.citation("↳ Toi\n« Que vois-tu sur le Rein ? »")["role"] == "user"
    assert ap.citation("« tout le message »\n\nquestion") is None          # l'ancienne forme : rien à retrouver
    assert ap.citation("Pourquoi KI3 ?") is None and ap.citation(None) is None


def test_la_bulle_citee_est_donnee_en_entier_avec_son_heure():
    b = ap.bloc(_tours(CITE))
    assert b.startswith("## La bulle approfondie\n")
    assert "approfondit ta bulle de 10h31, citée par ses deux premières lignes" in b
    assert "Quatrième ligne, jamais citée." in b and "**Le Gui de la lignée maternelle**" in b


def test_la_mise_en_forme_et_les_espaces_ne_comptent_pas():
    cite = "↳ DiGiSha\n«   Le  Gui de la lignée   maternelle\nIl se lit sur le Rein… »\n\nEt alors ?"
    assert "Quatrième ligne" in ap.bloc(_tours(cite))


def test_l_heure_departage_deux_bulles_qui_commencent_pareil():
    avant = [{"role": "assistant", "content": "Bonjour\nVoici la première.", "heure": "09h00"},
             {"role": "assistant", "content": "Bonjour\nVoici la seconde.", "heure": "09h05"}]
    assert "la première" in ap.bloc(_tours("↳ DiGiSha · 09h00\n« Bonjour\nVoici… »\n\n?", avant=avant))
    assert "la seconde" in ap.bloc(_tours("↳ DiGiSha\n« Bonjour\nVoici… »\n\n?", avant=avant))   # sans heure : la plus récente


def test_sa_propre_bulle_et_une_photo_qui_ne_compte_pas_pour_une_ligne():
    avant = [{"role": "user", "content": [{"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                                       "data": "iVBORw0KGgo="}},
                                          {"type": "text", "text": "Voici la planche\nRegarde le haut à gauche"}]},
             {"role": "assistant", "content": "Je vois trois couleurs."}]
    b = ap.bloc(_tours("↳ Toi\n« Voici la planche\nRegarde le haut à gauche »\n\nEt la quatrième ?", avant=avant))
    assert "approfondit sa propre bulle, citée" in b and "[photo]" in b


def test_introuvable_ou_sans_citation_rien_n_est_ajoute():
    assert ap.bloc(_tours("↳ DiGiSha · 10h31\n« Une bulle qui n'existe pas »\n\n?")) == ""
    assert ap.bloc(_tours("↳ Toi\n« Le Gui de la lignée maternelle »\n\n?")) == ""   # c'est une bulle de DiGiSha
    assert ap.bloc(_tours("Pourquoi KI3 ?")) == "" and ap.bloc([]) == ""
