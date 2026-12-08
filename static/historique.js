/* =====================================================================
   Divix — filtres de l'historique des pointages
   Chaque ligne porte ses critères (data-date AAAA-MM-JJ, data-statut,
   data-section, data-recherche). Comme sur les autres pages, le script
   marque les lignes (data-filtered) et pagination.js les affiche.
   ===================================================================== */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", function () {
    const tableau = document.getElementById("Table");
    if (!tableau || !document.getElementById("historique-content")) return;

    const champs = {
      recherche: document.getElementById("champrecherche"),
      section: document.getElementById("section"),
      debut: document.getElementById("date-debut"),
      fin: document.getElementById("date-fin"),
      statut: document.getElementById("statut"),
    };
    const lignes = tableau.querySelectorAll("tbody tr:not([data-empty-state])");

    function filtrer() {
      const q = (champs.recherche.value || "").trim().toLowerCase();
      const section = champs.section.value;
      const statut = champs.statut.value;
      const debut = champs.debut.value; // AAAA-MM-JJ : comparable comme du texte
      const fin = champs.fin.value;

      lignes.forEach(function (ligne) {
        const d = ligne.dataset;
        const visible =
          (!q || (d.recherche || "").includes(q)) &&
          (section === "toutes" || d.section === section) &&
          (statut === "tous" || d.statut === statut) &&
          (!debut || (d.date && d.date >= debut)) &&
          (!fin || (d.date && d.date <= fin));
        ligne.dataset.filtered = visible ? "" : "hidden";
      });
      document.dispatchEvent(new CustomEvent("bw:filtre", { detail: { table: tableau } }));
    }

    champs.recherche.addEventListener("input", filtrer);
    [champs.section, champs.debut, champs.fin, champs.statut].forEach(function (champ) {
      champ.addEventListener("change", filtrer);
    });

    const reinitialiser = document.getElementById("reset-filtres");
    if (reinitialiser) {
      reinitialiser.addEventListener("click", function () {
        champs.recherche.value = "";
        champs.section.value = "toutes";
        champs.statut.value = "tous";
        champs.debut.value = "";
        champs.fin.value = "";
        filtrer();
      });
    }
  });
})();
