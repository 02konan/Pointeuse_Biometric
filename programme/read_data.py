import pymysql
from programme.base_donnee import connexion


class AttendanceReadRepository:
    def __init__(self, connection_factory=None):
        self._connection_factory = (
            connexion if connection_factory is None else connection_factory
        )

    def read_raports(self, utilisateur_name):
        try:
            with self._connection_factory() as conn:
                with conn.cursor() as cursor:
                    sql = """
                    SELECT r.fichier, u.nom
                    FROM rapports r
                    JOIN utilisateurs u ON r.id_utilisateur = u.id
                    WHERE u.nom = %s
                    """
                    cursor.execute(sql, (utilisateur_name,))
                    return cursor.fetchall()
        except pymysql.MySQLError as e:
            print("Erreur MySQL :", e)
        except Exception as e:
            print("Erreur générale :", e)

    def read_matricule(self):
        try:
            with self._connection_factory() as conn:
                with conn.cursor() as cursor:
                    sql = "SELECT DISTINCT(professeur_code),professeur_nom FROM Programme"
                    cursor.execute(sql)
                    return cursor.fetchall()
        except pymysql.MySQLError as e:
            print("Erreur MySQL :", e)
        except Exception as e:
            print("Erreur générale :", e)

    def read_matricule_section(self, section_name):
        try:
            with self._connection_factory() as conn:
                with conn.cursor() as cursor:
                    sql = """
                 SELECT
                 e.IDEmploye,
                 e.Nom
                 FROM empreintes e
                 JOIN pointeuse pt ON pt.idPointeuse = e.idPointeuse
                 LEFT JOIN section s ON s.idPointeuse = pt.idPointeuse
                 WHERE s.IDSection =%s;
                 """
                    cursor.execute(sql,(section_name,))
                    return cursor.fetchall()
        except pymysql.MySQLError as e:
            print("Erreur MySQL :", e)
        except Exception as e:
            print("Erreur générale :", e)

    def read_data_from_db(self, section_name):
        data_base = self._connection_factory()
        try:
            with data_base.cursor() as cursor:
                sql1 = """
        SELECT COUNT(e.Nom) AS total_employes
        FROM empreintes e
        JOIN pointeuse pt ON pt.idPointeuse = e.IDPointeuse
        JOIN section s ON s.idPointeuse = pt.idPointeuse
        WHERE s.IDSection = %s;
        """
                sql2 = """SELECT COUNT(*) AS nb_presences
        FROM (
        SELECT p.IDEmploye
        FROM pointages p
        INNER JOIN pointeuse pt ON pt.idPointeuse = p.idPointeuse
        INNER JOIN section s ON s.idPointeuse = pt.idPointeuse
        WHERE DATE(p.date_pointage) = CURRENT_DATE()
         AND s.IDSection =%s
        GROUP BY p.IDEmploye
        HAVING COUNT(*) >= 2
        ) AS liste_presences;
        """
                sql3 = """SELECT COUNT(*) AS nb_retardataires
     FROM (
        SELECT
            p.IDEmploye,
            MIN(TIME(p.date_pointage)) AS heure_arrivee_reelle,
            pr.heure_arrivee AS heure_cours
        FROM pointages p
        JOIN Programme pr
            ON pr.professeur_code = p.IDEmploye
            AND pr.jour = p.jour_pointage
        JOIN section s ON s.idPointeuse = p.idPointeuse
        WHERE p.Status = 'Arrivée enregistrée'
        AND DATE(p.date_pointage) = CURRENT_DATE()
        AND p.IDEmploye IS NOT NULL
        AND s.IDSection =%s
        GROUP BY p.IDEmploye, pr.heure_arrivee
        HAVING heure_arrivee_reelle > pr.heure_arrivee
     ) AS retardataires;
       """
                sql4 = """SELECT COUNT(*) AS nb_absents
        FROM empreintes e
        LEFT JOIN pointages p
           ON p.IDEmploye = e.IDEmploye
          AND DATE(p.date_pointage) = CURRENT_DATE()
        LEFT JOIN pointeuse pt
           ON pt.idPointeuse = e.IDPointeuse
        LEFT JOIN section s
           ON s.idPointeuse = pt.idPointeuse
        WHERE s.IDSection = %s
      AND p.IDEmploye IS NULL;
       """
                sql5 = """SELECT DISTINCT e.Nom, p.date_pointage,p.Status,s.NomSection
         FROM pointages p
         JOIN empreintes e ON p.IDEmploye = e.IDEmploye
         JOIN pointeuse pt ON pt.idPointeuse = p.idPointeuse
         JOIN section s ON s.idPointeuse = pt.idPointeuse
         WHERE s.IDSection =%s
         ORDER BY p.date_pointage DESC
         LIMIT 10;
        """
                # Actifs du mois
                sql6_mois = """
            SELECT COUNT(DISTINCT sous.IDEmploye) AS employes_actifs_mois
            FROM (
            SELECT p.IDEmploye
            FROM pointages p
            JOIN empreintes e ON e.IDEmploye = p.IDEmploye
            JOIN pointeuse pt ON pt.idPointeuse = p.idPointeuse
            JOIN section s ON s.idPointeuse = pt.idPointeuse
            WHERE YEAR(p.date_pointage) = YEAR(CURRENT_DATE())
                AND MONTH(p.date_pointage) = MONTH(CURRENT_DATE())
                AND s.IDSection = %s
            GROUP BY p.IDEmploye, DATE(p.date_pointage)
            HAVING COUNT(p.date_pointage) >= 2
            ) AS sous;
            """
                # Jours travaillés dans le mois
                sql7_mois = """
            SELECT COUNT(DISTINCT DATE(p.date_pointage)) AS jours_travailles
            FROM pointages p
            JOIN pointeuse pt ON pt.idPointeuse = p.idPointeuse
            JOIN section s ON s.idPointeuse = pt.idPointeuse
            WHERE YEAR(p.date_pointage) = YEAR(CURRENT_DATE())
            AND MONTH(p.date_pointage) = MONTH(CURRENT_DATE())
            AND s.IDSection = %s;
           """
                # Retards du mois
                sql8_mois = """
             SELECT COUNT(DISTINCT p.IDEmploye) AS employes_retard_mois
             FROM pointages p
             JOIN pointeuse pt ON pt.idPointeuse = p.idPointeuse
             JOIN section s ON s.idPointeuse = pt.idPointeuse
             WHERE YEAR(p.date_pointage) = YEAR(CURRENT_DATE())
             AND MONTH(p.date_pointage) = MONTH(CURRENT_DATE())
             AND TIME(p.date_pointage) > '08:30:00'
             AND NOT EXISTS (
             SELECT 1
             FROM pointages p2
             WHERE p2.IDEmploye = p.IDEmploye
                AND DATE(p2.date_pointage) = DATE(p.date_pointage)
                AND TIME(p2.date_pointage) <= '08:30:00'
             )
             AND s.IDSection = %s;
             """
                # --- Exécution ---
                cursor.execute(sql1, (section_name,))
                total_eleves = cursor.fetchone()[0]

                cursor.execute(sql2, (section_name,))
                total_Presents = cursor.fetchone()[0]

                cursor.execute(sql3, (section_name,))
                total_retard = cursor.fetchone()[0]

                cursor.execute(sql4, (section_name,))
                total_absents = cursor.fetchone()[0]

                cursor.execute(sql5, (section_name,))
                activite_recentes = cursor.fetchall()

                cursor.execute(sql6_mois, (section_name,))
                employes_actifs_mois = cursor.fetchone()[0]

                cursor.execute(sql7_mois, (section_name,))
                jours_travailles_mois = cursor.fetchone()[0]

                cursor.execute(sql8_mois, (section_name,))
                employes_retard_mois = cursor.fetchone()[0]

                return (
                        total_eleves, total_Presents, total_retard, activite_recentes, total_absents,
                        employes_actifs_mois, jours_travailles_mois, employes_retard_mois
                )
        except Exception as e:
            print("Erreur lors de la lecture des données du tableau de bord :", e)
            return None

    def historique_pointage(self, section_name):
        try:
            with self._connection_factory() as conn:
                with conn.cursor() as cursor:
                    sql="""
                 SELECT DISTINCT e.Nom, date(p.date_pointage) as date_pointage,time(p.date_pointage) as heure_pointage, p.Status,s.NomSection
                 FROM pointages p
                 JOIN empreintes e ON p.IDEmploye = e.IDEmploye
                 JOIN pointeuse pt ON pt.idPointeuse = p.idPointeuse
                 JOIN section s ON s.idPointeuse = pt.idPointeuse
                 WHERE s.IDSection=%s
                 ORDER BY p.date_pointage DESC
                """
                    cursor.execute(sql,(section_name))
                    return cursor.fetchall()
        except pymysql.MySQLError as e:
            print("Erreur MySQL :", e)
        except Exception as e:
            print("Erreur générale :", e)

    def read_data_from_pr(self, prof_code):
        data_base = self._connection_factory()
        try:
            with data_base.cursor() as cursor:
                sql1="""
                    SELECT COUNT(p.IDEmploye) AS nb_pointages
                    FROM pointages p
                    JOIN pointeuse pt
                    ON pt.idPointeuse = p.idPointeuse
                    AND p.IDEmploye =%s;
                     """

                sql2 = """SELECT COUNT(*) AS nb_presences
     FROM (
        SELECT p.IDEmploye
        FROM pointages p
        JOIN empreintes e
            ON e.IDEmploye = p.IDEmploye
        JOIN employe emp
            ON emp.matricule = e.IDEmploye
        JOIN pointeuse pt
            ON pt.idPointeuse = p.idPointeuse
        WHERE emp.matricule =%s
        GROUP BY p.IDEmploye
        HAVING COUNT(p.IDEmploye) >= 2
     ) AS presence_employe;
     """
                sql3 = """SELECT COUNT(*) AS nb_retards
     FROM (
        SELECT DATE(p.date_pointage) AS jour, MIN(TIME(p.date_pointage)) AS heure_arrivee
        FROM pointages p
        WHERE p.IDEmploye = %s
        GROUP BY DATE(p.date_pointage)
        HAVING heure_arrivee > '08:00:00'
     ) AS retard_jours;
     """
                sql4 = """SELECT COUNT(*) AS nb_absences
    FROM (
        SELECT DATE(p.date_pointage) AS jour
        FROM pointeuse pt
        LEFT JOIN pointages p
               ON p.idPointeuse = pt.idPointeuse
        WHERE p.IDEmploye=%s AND p.IDEmploye IS NULL
        GROUP BY DATE(p.date_pointage), pt.idPointeuse
    ) AS absences;
    """
                sql5 = """SELECT DISTINCT e.Nom, p.date_pointage, p.Status,s.NomSection
    FROM pointages p
    JOIN empreintes e ON p.IDEmploye = e.IDEmploye
    JOIN pointeuse pt ON pt.idPointeuse = p.idPointeuse
    JOIN section s ON s.idPointeuse = pt.idPointeuse
    WHERE p.IDEmploye =%s
    ORDER BY p.date_pointage DESC
    LIMIT 10;
    """
                cursor.execute(sql1, (prof_code,))
                total_Pointage = cursor.fetchone()[0]

                cursor.execute(sql2, (prof_code,))
                total_Presents = cursor.fetchone()[0]

                cursor.execute(sql3, (prof_code,))
                total_retard = cursor.fetchone()[0]

                cursor.execute(sql4, (prof_code,))
                total_absents = cursor.fetchone()[0]

                cursor.execute(sql5, (prof_code,))
                activite_recentes = cursor.fetchall()
                return (
                        total_Pointage,total_Presents, total_retard, activite_recentes, total_absents
                )
        except Exception as e:
            print("Erreur lors de la lecture des données du tableau de bord :", e)
            return None

    def read_data_employe(self, section_name):
        """Employés, avec en dernière colonne « enrôlé » : une empreinte est
        enregistrée pour une pointeuse de la section (même règle que
        l'ancien filtre, qui masquait ces employés au lieu de les signaler)."""
        try:
            with self._connection_factory() as conn:
                with conn.cursor() as cursor:
                    sql = """SELECT DISTINCT
        e.matricule,
        e.telephone,
        p.professeur_nom AS Nom,
        e.adresse,
        e.email,
        e.poste,
        e.date_embauche,
        e.section,
        e.ID_Employe,
        EXISTS (
            SELECT 1
            FROM empreintes em
            JOIN pointeuse pt
                ON pt.idPointeuse = em.idPointeuse
            JOIN section s
                ON s.idPointeuse = pt.idPointeuse
            WHERE s.IDSection = %s
              AND em.IDEmploye = e.matricule
        ) AS enrole
    FROM employe e
    LEFT JOIN Programme p
        ON e.matricule = p.professeur_code
    ORDER BY e.ID_Employe DESC

    """
                    cursor.execute(sql,section_name)
                    return cursor.fetchall()
        except pymysql.MySQLError as e:
            print("Erreur MySQL :", e)
        except Exception as e:
            print("Erreur générale :", e)

    def read_matricules_avec_carte(self):
        """Matricules qui ont une carte, d'après la table de partage entre
        pointeuses. Vide si elle n'existe pas encore (créée par l'application
        de bureau au premier démarrage)."""
        try:
            with self._connection_factory() as conn:
                with conn.cursor() as cursor:
                    cursor.execute("SELECT identifiant FROM utilisateurs_pointeuse WHERE carte > 0")
                    return {str(ligne[0]) for ligne in cursor.fetchall()}
        except Exception:
            return set()

    def read_data_presence(self, section_name):
        try:
            with self._connection_factory() as conn:
                with conn.cursor() as cursor:
                    sql="""SELECT
        pr.professeur_code,
        pr.professeur_nom,
        arrivee,
        depart,
        p.jour_pointage,
        DATE(p.date_pointage) AS date_pointage,
        Duree_initial,
        pp.Status,
        pr.heure_arrivee,
        TIMEDIFF(depart,arrivee) AS temps_presence
    FROM pointage_programe pp
    JOIN Programme pr ON pr.IDProgramme = pp.IDProgramme
    JOIN pointages p ON pp.IDPointage = p.id
    JOIN pointeuse pt ON pt.idPointeuse = p.idPointeuse
    JOIN section s ON s.idPointeuse = pt.idPointeuse
      AND s.IDSection = %s
    GROUP BY pr.professeur_code, pr.professeur_nom, DATE(p.date_pointage)
    ORDER BY p.date_pointage DESC, temps_presence;
                          """
                    cursor.execute(sql, (section_name,))
                    return cursor.fetchall()
        except pymysql.MySQLError as e:
            print("Erreur MySQL :", e)
        except Exception as e:
            print("Erreur générale :", e)

    def read_data_pointeuse(self):
        try:
            with self._connection_factory() as conn:
                with conn.cursor() as cursor:
                    cursor.execute("SELECT NomPointeuse,Model,Emplacement,AdresseIP, Serie, Type,EstEnligne AS etat FROM pointeuse")
                    return cursor.fetchall()
        except pymysql.MySQLError as e:
            print("Erreur MySQL :", e)
        except Exception as e:
            print("Erreur générale :", e)

    def verification_utilisateur(self, username, password):
        try:
            with self._connection_factory() as conn:
                with conn.cursor() as cursor:
                    sql = """
                    SELECT utilisateurs.id as identifiants, utilisateurs.nom as nom_utilisateur,
                           roles.nom as nom_roles, utilisateurs.mot_de_passe,
                           roles.id as role_id, utilisateurs.IDSection as id_section
                    FROM utilisateurs
                    JOIN roles ON utilisateurs.role_id = roles.id
                    WHERE utilisateurs.nom = %s AND utilisateurs.mot_de_passe = %s
                    """
                    cursor.execute(sql, (username, password))
                    result = cursor.fetchone()
                    if result:
                        return {
                            'identifiants': result[0],
                            'nom_utilisateur': result[1],
                            'nom_roles': result[2],
                            'mot_de_passe': result[3],
                            'role_id': result[4],
                            'id_section': result[5]
                        }
                    return None
        except pymysql.MySQLError as e:
            print("Erreur MySQL :", e)
            return None
        except Exception as e:
            print("Erreur générale :", e)
            return None

    def verification_prof(self, code):
        try:
            with self._connection_factory() as conn:
                with conn.cursor() as cursor:
                    sql = """
                        SELECT
                            matricule,
                            roles.nom AS nom_roles
                        FROM employe
                        JOIN roles ON employe.id_role = roles.id
                        WHERE matricule = %s;
                    """
                    cursor.execute(sql, (code,))
                    resultat = cursor.fetchone()
                    if resultat:
                        return {
                            "Matricule": resultat[0],
                            "nom_roles": resultat[1]
                        }
                    return None
        except pymysql.MySQLError as e:
            print("Erreur SQL:", e)
            return None
        except Exception as e:
            print("Erreur Generale:", e)
            return None

    def read_idsection(self):
        try:
            with self._connection_factory() as conn:
                with conn.cursor() as cursor:
                    cursor.execute("SELECT IDSection, NomSection FROM section")
                    return cursor.fetchall()
        except pymysql.MySQLError as e:
            print("Erreur MySQL :", e)
        except Exception as e:
            print("Erreur générale :", e)

    def read_idrole(self):
        try:
            with self._connection_factory() as conn:
                with conn.cursor() as cursor:
                    cursor.execute("SELECT id, nom FROM roles")
                    return cursor.fetchall()
        except pymysql.MySQLError as e:
            print("Erreur MySQL :", e)
        except Exception as e:
            print("Erreur générale :", e)

    def read_utilisateur(self):
        try:
            with self._connection_factory() as conn:
                with conn.cursor() as cursor:
                    sql = """
                    SELECT utilisateurs.id, utilisateurs.nom, email, mot_de_passe,
                           roles.nom as roles, Nomsection
                    FROM utilisateurs
                    JOIN section ON section.IDSection = utilisateurs.IDSection
                    JOIN roles ON roles.id = utilisateurs.role_id
                    """
                    cursor.execute(sql)
                    return cursor.fetchall()
        except pymysql.MySQLError as e:
            print("Erreur MySQL :", e)
        except Exception as e:
            print("Erreur générale :", e)

    def generer_presence(self, date_debut, date_fin,idemployee,section_name):
        try:
            with self._connection_factory() as conn:
                with conn.cursor() as cursor:
                    sql = """
                    SELECT
        pr.professeur_nom,jour_pointage,
        DATE(p.date_pointage) AS date_pointage,
        s.NomSection as Section,
        SEC_TO_TIME(SUM(TIME_TO_SEC(pr.duree_cours))) AS total_heures_cours,
        SEC_TO_TIME(SUM(TIME_TO_SEC(pp.Duree_finale))) AS total_heures_effectuer,
        SEC_TO_TIME(SUM(TIME_TO_SEC(pp.Duree_finale)) - SUM(TIME_TO_SEC(pr.duree_cours))) AS ecart,
        CASE
            WHEN SUM(TIME_TO_SEC(pp.Duree_finale)) = SUM(TIME_TO_SEC(pr.duree_cours)) THEN 'Complet'
            WHEN SUM(TIME_TO_SEC(pp.Duree_finale)) < SUM(TIME_TO_SEC(pr.duree_cours)) THEN 'Manque du temps'
            WHEN SUM(TIME_TO_SEC(pp.Duree_finale)) > SUM(TIME_TO_SEC(pr.duree_cours)) THEN 'Excédent'
            ELSE 'Non défini'
        END AS observation
        FROM pointage_programe pp
        JOIN Programme pr ON pr.IDProgramme = pp.IDProgramme
        JOIN pointages p ON p.id = pp.IDPointage
        JOIN pointeuse pt on pt.idPointeuse=p.IDPointeuse
        JOIN section s on s.idPointeuse=pt.idPointeuse
        WHERE DATE(p.date_pointage) BETWEEN %s AND %s AND p.IDEmploye=%s AND s.IDSection = %s
        GROUP BY pr.professeur_nom, jour_pointage, p.date_pointage
        ORDER BY p.date_pointage;
                    """
                    cursor.execute(sql, (date_debut, date_fin, idemployee, section_name))
                    return cursor.fetchall()
        except pymysql.MySQLError as e:
            print("Erreur MySQL :", e)
        except Exception as e:
            print("Erreur générale :", e)

    def generer_retard(self, date_debut_retard, date_fin_retard, section_name):
        try:
            with self._connection_factory() as conn:
                with conn.cursor() as cursor:
                    sql = """
                    SELECT
                      e.Nom,
                      DATE(eu.date_pointage) AS date_pointage,
                      MIN(TIME(eu.date_pointage)) AS heure_arrivee,
                      MAX(TIME(eu.date_pointage)) AS heure_depart,
                      TIMEDIFF(MAX(eu.date_pointage), MIN(eu.date_pointage)) AS temps_presence
                    FROM pointages eu
                    JOIN empreintes e ON e.IDEmploye = eu.IDEmploye
                    JOIN pointeuse pt ON e.IDPointeuse = pt.idPointeuse
                    JOIN section s ON pt.idPointeuse = s.idPointeuse
                    WHERE DATE(eu.date_pointage) BETWEEN %s AND %s
                      AND s.IDSection = %s
                    GROUP BY eu.IDEmploye, DATE(eu.date_pointage), e.Nom
                    HAVING COUNT(*) >= 2
                       AND MIN(TIME(eu.date_pointage)) > '08:00:00'
                    ORDER BY date_pointage;
                    """
                    cursor.execute(sql, (date_debut_retard, date_fin_retard, section_name))
                    return cursor.fetchall()
        except pymysql.MySQLError as e:
            print("Erreur MySQL :", e)
        except Exception as e:
            print("Erreur générale :", e)

    def generer_absence(self, date_debut_absence, date_fin_absence, section_name):
        try:
            with self._connection_factory() as conn:
                with conn.cursor() as cursor:
                    sql = """
                    SELECT
                      e.Nom,
                      DATE(eu.date_pointage) AS date_pointage,
                      MIN(TIME(eu.date_pointage)) AS heure_arrivee,
                      MAX(TIME(eu.date_pointage)) AS heure_depart,
                      TIMEDIFF(MAX(eu.date_pointage), MIN(eu.date_pointage)) AS temps_presence
                    FROM pointages eu
                    JOIN empreintes e ON e.IDEmploye = eu.IDEmploye
                    JOIN pointeuse pt ON pt.idPointeuse = e.IDPointeuse
                    JOIN section s ON s.idPointeuse = pt.idPointeuse
                    WHERE DATE(eu.date_pointage) BETWEEN %s AND %s
                      AND s.IDSection = %s
                      AND eu.IDEmploye != 0
                    GROUP BY eu.IDEmploye, DATE(eu.date_pointage), e.Nom
                    HAVING COUNT(*) < 2
                    ORDER BY date_pointage;
                    """
                    cursor.execute(sql, (date_debut_absence, date_fin_absence, section_name))
                    return cursor.fetchall()
        except pymysql.MySQLError as e:
            print("Erreur MySQL :", e)
        except Exception as e:
            print("Erreur générale :", e)

    def generer_unique_presence(self, date1, date2,section_name,Matricule):
        try:
            with self._connection_factory() as conn:
                with conn.cursor() as cursor:
                    sql = """
                    SELECT
        Date(p.date_pointage) AS Date_de_pointage,
        jour_pointage,
        SEC_TO_TIME(SUM(TIME_TO_SEC(pr.duree_cours))) AS total_heures_cours,
        SEC_TO_TIME(SUM(TIME_TO_SEC(pp.Duree_finale))) AS total_heures_effectuer,
        SEC_TO_TIME(SUM(TIME_TO_SEC(pp.Duree_finale)) - SUM(TIME_TO_SEC(pr.duree_cours))) AS ecart,
        CASE
            WHEN SUM(TIME_TO_SEC(pp.Duree_finale)) = SUM(TIME_TO_SEC(pr.duree_cours)) THEN 'Complet'
            WHEN SUM(TIME_TO_SEC(pp.Duree_finale)) < SUM(TIME_TO_SEC(pr.duree_cours)) THEN 'Manque du temps'
            WHEN SUM(TIME_TO_SEC(pp.Duree_finale)) > SUM(TIME_TO_SEC(pr.duree_cours)) THEN 'Excédent'
            ELSE 'Non défini'
        END AS observation
    FROM pointage_programe pp
    JOIN Programme pr ON pr.IDProgramme = pp.IDProgramme
    JOIN pointages p ON p.id = pp.IDPointage
    JOIN pointeuse pt ON pt.idPointeuse = p.IDPointeuse
    JOIN section s ON s.idPointeuse = pt.idPointeuse
    WHERE DATE(eu.date_pointage) BETWEEN %s AND %s
    AND s.IDSection = %s AND p.IDEmploye =%s
    GROUP BY pr.professeur_nom, p.date_pointage
    ORDER BY p.date_pointage;
                    """
                    cursor.execute(sql, (date1, date2,section_name,Matricule))
                    return cursor.fetchall()
        except pymysql.MySQLError as e:
            print("Erreur MySQL :", e)
        except Exception as e:
            print("Erreur générale :", e)

    def pointage_invalid(self, section_name):
        try:
            with self._connection_factory() as conn:
                with conn.cursor() as cursor:
                    sql = """SELECT
        p.professeur_code,
        p.professeur_nom,
        DATE(ptg.date_pointage) AS date_pointage,
        po.idPointeuse,
        TIME(ptg.date_pointage) AS heure_pointage,
        p.heure_arrivee,
        p.heure_depart,
        p.duree_cours,
        ptg.jour_pointage
    FROM Programme p
    INNER JOIN pointages ptg
        ON p.professeur_code = ptg.IDEmploye
        AND ptg.jour_pointage = p.jour
    INNER JOIN pointeuse po
        ON po.idPointeuse = ptg.idPointeuse
    INNER JOIN section s
        ON s.idPointeuse = po.idPointeuse
    WHERE s.IDSection = %s AND DATE(date_pointage)=CURRENT_DATE()
    GROUP BY
        p.professeur_code,
        DATE(ptg.date_pointage),
        po.idPointeuse,
        ptg.jour_pointage,
        p.professeur_nom,
        p.heure_arrivee,
        p.heure_depart,
        p.duree_cours
    HAVING COUNT(DISTINCT ptg.id) = 1
    ORDER BY p.professeur_code;

                    """
                    cursor.execute(sql, (section_name,))
                    return cursor.fetchall()
        except pymysql.MySQLError as e:
            print("Erreur MySQL :", e)
            return []

    def historique_data(self):
        try:
            with self._connection_factory() as conn:
                with conn.cursor() as cursor:
                    sql="""
                 SELECT DISTINCT e.Nom, p.date_pointage, p.Status,s.NomSection
                 FROM pointages p
                 JOIN empreintes e ON p.IDEmploye = e.IDEmploye
                 JOIN pointeuse pt ON pt.idPointeuse = p.idPointeuse
                 JOIN section s ON s.idPointeuse = pt.idPointeuse
                 ORDER BY p.date_pointage DESC
                """
                    cursor.execute(sql)
                    return cursor.fetchall()
        except pymysql.MySQLError as e:
            print("Erreur MySQL :", e)
        except Exception as e:
            print("Erreur générale :", e)

    def pointeuse(self, section_name):
        try:
            with self._connection_factory() as conn:
                sql="""SELECT idPointeuse FROM pointeuse WHERE idPointeuse
                    IN (SELECT idPointeuse FROM section WHERE IDSection = %s)"""
                with conn.cursor() as cursor:
                    cursor.execute(sql,(section_name,))
                    return cursor.fetchone()
        except pymysql.MySQLError as e:
            print("Erreur MySQL :", e)
            return None


_service = AttendanceReadRepository(connection_factory=connexion)
read_raports = _service.read_raports
read_matricule = _service.read_matricule
read_matricule_section = _service.read_matricule_section
read_data_from_db = _service.read_data_from_db
historique_pointage = _service.historique_pointage
read_data_from_pr = _service.read_data_from_pr
read_data_employe = _service.read_data_employe
read_matricules_avec_carte = _service.read_matricules_avec_carte
read_data_presence = _service.read_data_presence
read_data_pointeuse = _service.read_data_pointeuse
verification_utilisateur = _service.verification_utilisateur
verification_prof = _service.verification_prof
read_idsection = _service.read_idsection
read_idrole = _service.read_idrole
read_utilisateur = _service.read_utilisateur
generer_presence = _service.generer_presence
generer_retard = _service.generer_retard
generer_absence = _service.generer_absence
generer_unique_presence = _service.generer_unique_presence
pointage_invalid = _service.pointage_invalid
historique_data = _service.historique_data
pointeuse = _service.pointeuse
