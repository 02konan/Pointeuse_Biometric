import os
import sys

# Divix.exe compilé sans console : pas de sys.stdout. Les messages vont dans un
# fichier journal, redirigé avant les autres imports pour ne rien perdre.
if getattr(sys, "frozen", False) and sys.stdout is None:
    from programme.bureau import rediriger_vers_fichier
    rediriger_vers_fichier()

from flask import render_template, request,send_file, redirect, url_for, jsonify, Response, session, flash
from programme.read_data import historique_pointage,read_data_from_pr,verification_prof,pointage_invalid,read_raports,read_data_from_db,read_utilisateur,read_idsection,read_idrole,read_matricule, read_data_employe,read_data_presence,read_data_pointeuse,verification_utilisateur,generer_presence
from programme.Creat_data import creat_data_employee, creat_data_pointeuse,cret_User
from programme.detecteur import get_etats_pointeuses
from programme.attendance import programme_valider
from programme.read_superadmin import historique_data,read_data_Admin,read_admin_presence,pointage_admin_invalid,data_chatjs,generer_presence_idsection,generer_presence_idemployee
from programme.enrollement import enroler_carte, enroler_utilisateur
from programme.arriere_plan import demarrer_services
from werkzeug.utils import secure_filename
from programme.gerenerateurPdf import generer_fiche_presence_pdf
from datetime import datetime
from functools import wraps
import threading
from programme.eduflowApi import api_programme
from programme.emploi_du_temps import EmploiDuTempsService, ErreurImport, MODELE_CSV
from programme.transfert_utilisateurs import TransfertUtilisateurs, ErreurTransfert
import os
from App.factory import ApplicationFactory



UPLOADS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')

class ReportFileService:
    def __init__(self, uploads_directory):
        self._uploads_directory = uploads_directory

    def path_for(self, name):
        safe_name = secure_filename(name or '')
        if not safe_name:
            return None
        return os.path.join(self._uploads_directory, safe_name)


class WebSession:
    @staticmethod
    def init_session():
        if 'user_type' not in session:
            session['user_type'] = None
        if 'section_id' not in session:
            session['section_id'] = None
        if 'professeur_code' not in session:
            session['professeur_code'] = None
        if 'connecter' not in session:
            session['connecter'] = False

    @staticmethod
    def before_request():
        WebSession.init_session()

    @staticmethod
    def injecter_variables_globales():
        """Expose shared values to all templates."""
        return {'now_year': datetime.now().year}


class WebAuthentication:
    @staticmethod
    def login_required(view):
        @wraps(view)
        def decorated_function(*args, **kwargs):
            if 'connecter' not in session or not session['connecter']:
                return redirect(url_for('login'))
            return view(*args, **kwargs)
        return decorated_function

    @staticmethod
    def role_required(role):
        def decorator(view):
            @wraps(view)
            def decorated_function(*args, **kwargs):
                if 'role' not in session or session['role'].lower() != role.lower():
                    flash("Accès refusé : vous n'avez pas les droits nécessaires.", "danger")
                    return redirect(url_for('index'))
                return view(*args, **kwargs)
            return decorated_function
        return decorator


report_file_service = ReportFileService(UPLOADS_DIR)
chemin_rapport = report_file_service.path_for
init_session = WebSession.init_session
before_request = WebSession.before_request
injecter_variables_globales = WebSession.injecter_variables_globales
login_required = WebAuthentication.login_required
role_required = WebAuthentication.role_required


class WebController:
    @staticmethod
    def login():
        if 'connecter' in session and session['connecter']:
            return redirect(url_for('index'))
        if request.method == 'POST':
            username = request.form['username']
            password = request.form['password']

            utilisateur = verification_utilisateur(username, password)
            if utilisateur:
                session.clear()
                session.permanent = True
                session['connecter'] = True
                session['username'] = username
                session['identifiant'] = utilisateur['identifiants']
                session['role'] = utilisateur['nom_roles']
                session['section'] = utilisateur['id_section']

                if utilisateur['nom_roles'].lower() == 'superadmin':
                    return redirect(url_for('index'))
                elif utilisateur['nom_roles'].lower() == 'admin':
                    return redirect(url_for('index'))
                else:
                    return redirect(url_for('index'))
            else:
                flash("Identifiants incorrects. Veuillez réessayer.", "danger")
        return render_template('login.html')

    @staticmethod
    def login_prof():
        if 'connecter' in session and session['connecter']:
            return redirect(url_for('index'))
        if request.method == 'POST':
            code = request.form['code']
            utilisateur = verification_prof(code)
            if utilisateur is None:
                flash("Identifiants incorrects. Veuillez réessayer.", "danger")
            elif utilisateur is not None and utilisateur:
                session.clear()
                session.permanent = True
                session['connecter'] = True
                session['username'] = code
                session['role'] = utilisateur['nom_roles']
                session['section'] = utilisateur['Matricule']
                return redirect(url_for('index'))
            else:
                flash("Identifiants incorrects. Veuillez réessayer.", "danger")
        return render_template('login.html')

    @staticmethod
    def index():
        if 'connecter' not in session or not session['connecter']:
            return redirect(url_for('login'))

        pointeuses = get_etats_pointeuses()
        return render_template('index.html', active_page='index', pointeuses=pointeuses)

    @staticmethod
    def enregistrement():
        telephone = request.form['telephone']
        email = request.form['email']
        date = request.form['joinDate']
        poste = request.form['position']
        address = request.form['address']
        section = request.form['section']
        idEmploye = request.form['idEmploye']
        # photo = request.files.get('image')
        role_id=3

        # chemin = None
        # if photo and photo.filename != '':
        #     chemin = os.path.join('uploads', secure_filename(photo.filename))
        #     os.makedirs(os.path.dirname(chemin), exist_ok=True)
        #     photo.save(chemin)

        creat_data_employee(idEmploye, telephone, address, email, poste, date, section,role_id)
        flash("Employé enregistré avec succès !", "success")
        return redirect(url_for('intf_employee'))

    @staticmethod
    @login_required
    def dashboard_data():
        if session.get("role") == "professeur":
            # Dashboard professeur
            data_user = read_data_from_pr(session['section'])
            if data_user:
                total_Pointage, presents, retard, activites, total_absents = data_user
                return jsonify({
                    'pointage': total_Pointage,
                    'presents_user': presents,
                    'retard_user': retard,
                    'absents_user': total_absents,
                    'activité_recentes_user': activites,
                    'pourcentage_presents_user': round((presents / total_Pointage) * 100, 2) if total_Pointage else 0,
                    'pourcentage_absents_user': round((total_absents / total_Pointage) * 100, 2) if total_Pointage else 0,
                    'pourcentage_retards_user': round((retard / total_Pointage) * 100, 2) if total_Pointage else 0,
                })
        else:
            # Dashboard admin
            data = read_data_from_db(session['section'])
            if data:
                total_eleves, presents, retard, activites, total_absents, \
                employes_actifs_mois, jours_travailles_mois, employes_retard_mois = data

                return jsonify({
                    'total_eleves': total_eleves,
                    'presents': presents,
                    'retard': retard,
                    'absents': total_absents,
                    'pourcentage_presents': round((presents / total_eleves) * 100, 2) if total_eleves else 0,
                    'pourcentage_absents': round((total_absents / total_eleves) * 100, 2) if total_eleves else 0,
                    'pourcentage_retards': round((retard / total_eleves) * 100, 2) if total_eleves else 0,
                    'activité_recentes': activites,
                    'employes_actifs_mois': employes_actifs_mois,
                    'jours_travailles_mois': jours_travailles_mois,
                    'employes_retard_mois': employes_retard_mois,
                })
        return jsonify({})

    @staticmethod
    @login_required
    def horair_calculer():
        return jsonify({"message": "Calcul de l'horaire effectué avec succès"})

    @staticmethod
    @login_required
    def dashboard_admin():
       if session.get('role')=="superadmin":

            try:
                data_Admin = read_data_Admin()
                read_chatjs=data_chatjs()

                if data_Admin is None or read_chatjs is None:
                    return jsonify({
                        "success": False,
                        "error": "Erreur lors de la récupération des données"
                    }), 500

                # Déstructuration des données selon read_data_Admin()
                (
                    total_employes,
                    total_Presents,
                    total_retard,
                    activite_recentes,
                    total_absents,
                    employes_actifs_mois,
                    jours_travailles_mois,
                    employes_retard_mois
                ) = data_Admin

                (
                    chartjs_Presents,
                    chartjs_retard,
                    chartjs_absents,
                )=read_chatjs
                labels=[]
                chartjs_Presents_formatees=[]
                chartjs_retard_formatees=[]
                chartjs_absents_formatees=[]

                # Les trois séries couvrent les mêmes jours : les libellés ne sont
                # collectés qu'une fois, sinon l'axe du graphique est trois fois trop long.
                for iteme_presents_chart in chartjs_Presents:
                    labels.append(iteme_presents_chart[0])
                    chartjs_Presents_formatees.append(iteme_presents_chart[1])

                for iteme_retard_chart in chartjs_retard:
                    chartjs_retard_formatees.append(iteme_retard_chart[1])

                for iteme_absents_chart in chartjs_absents:
                    chartjs_absents_formatees.append(iteme_absents_chart[1])


                # Formater les activités récentes
                activites_formatees = []
                for activite in activite_recentes:
                    activites_formatees.append({
                        "nom": activite[0],  # Nom
                        "date_pointage": activite[1].strftime("%Y-%m-%d %H:%M:%S") if activite[1] else None,
                        "status": activite[2],  # Status
                        "section": activite[3]  # NomSection
                    })

                # Réponse structurée
                return jsonify({
                    "success": True,
                    "total_employes": total_employes,
                    "total_presents": total_Presents,
                    "total_retard": total_retard,
                    "total_absents": total_absents,
                    "employes_actifs_mois": employes_actifs_mois,
                    "jours_travailles_mois": jours_travailles_mois,
                    "employes_retard_mois": employes_retard_mois,
                    "activite_recentes": activites_formatees,
                    "chartjs_Presents":chartjs_Presents_formatees,
                    "chartjs_retard":chartjs_retard_formatees,
                    "chartjs_absents":chartjs_absents_formatees,
                    "labels":labels

                }), 200

            except ValueError as e:
                # Erreur de déstructuration des données
                return jsonify({
                    "success": False,
                    "error": "Format de données invalide",
                    "details": str(e)
                }), 500

            except Exception as e:
                # Erreur inattendue
                return jsonify({
                    "success": False,
                    "error": "Erreur serveur interne",
                    "details": str(e)
                }), 500

       # Sans ce retour, la vue renvoyait None (erreur 500) pour tout autre rôle.
       else:
            return jsonify({
                "success": False,
                "error": "Accès refusé : tableau de bord réservé au superadmin"
            }), 403

    @staticmethod
    def intf_historique():
        section = read_idsection()
        info_section = section
        table_info = []
        for NomSection in info_section:
            table_info.append({
                "Nom": NomSection[1]
            })

        # Récupérer les activités récentes selon le rôle
        activites_formatees = []
        if session['role'] == "superadmin":
            activite_recentes = historique_data() or []
        else:
            activite_recentes = historique_pointage(session['section']) or []
        # Formater les activités pour la vue
        for activite in activite_recentes:
            activites_formatees.append({
                "nom": activite[0],
                "date_pointage": activite[1].strftime("%d-%m-%Y") if activite[1] else None,
                # Date au format AAAA-MM-JJ pour les filtres de date de la page.
                "date_iso": activite[1].strftime("%Y-%m-%d") if activite[1] else "",
                "heure_pointage": activite[2],
                "status": activite[3],
                "section": activite[4]
            })

        return render_template('historique.html', active_page='pointage', historique=activites_formatees, sections=table_info)

    @staticmethod
    @login_required
    def intf_employee():
        data = read_data_employe(session['section'])
        id_employee=read_matricule()
        table = []
        table_info=[]
        for info_user in id_employee:   
            lecture_info={
                'Code':info_user[0],
                'Nom':info_user[1]
            }
            table_info.append(lecture_info)
        for donnee in data:
            information = {
                'Matricule': donnee[0],
                'Telephone': donnee[1],
                'Nom': donnee[2],
                'Adresse': donnee[3],
                'email': donnee[4],
                'Poste': donnee[5],
                'section': donnee[7],
            }
            table.append(information)
        return render_template('employee.html', active_page='employee', resultats=table,user_id=table_info)

    @staticmethod
    @login_required
    def intf_presence():
        table = []
        table_admin = []
        if session.get('role') == "admin":
            data = read_data_presence(session['section'])
            for donnee in data:
                code = donnee[0]
                Nom = donnee[1]
                arrive = donnee[2]
                depart = donnee[3]
                jour = donnee[4]
                date = donnee[5]
                Duree_initial = donnee[6]
                Statut = donnee[7]
                temps_presence = donnee[9]
                couleur_st = "success" if Statut == "Présent" else "danger"
                resultat = {
                    'Matricule': code,
                    'Nom': Nom,
                    'arrivee': arrive,
                    'depart': depart,
                    'jour': jour,
                    'Date': date,
                    'Duree_initial': Duree_initial,
                    'Duree_presence': temps_presence,
                    'Statut': Statut,
                    'couleur_statut': couleur_st
                }
                table.append(resultat)
        elif session.get('role') == "superadmin":
            data_admin = read_admin_presence()
            for donnee in data_admin:
                code_admin = donnee[0]
                Nom_admin = donnee[1]
                arrive_admin = donnee[2]
                depart_admin = donnee[3]
                jour_admin = donnee[4]
                date_admin = donnee[5]
                Duree_initial_admin = donnee[6]
                Statut_admin = donnee[7]
                temps_presence_admin = donnee[9]
                couleur_st_admin = "success" if Statut_admin == "Présent" else "danger"
                resultat = {
                    'Matricule': code_admin,
                    'Nom': Nom_admin,
                    'arrivee': arrive_admin,
                    'depart': depart_admin,
                    'jour': jour_admin,
                    'Date': date_admin,
                    'Duree_initial': Duree_initial_admin,
                    'Duree_presence': temps_presence_admin,
                    'Statut': Statut_admin,
                    'couleur_statut': couleur_st_admin
                }
                table_admin.append(resultat)
        return render_template('presence.html', active_page='presence', resultats=table, resultats_admin=table_admin)

    @staticmethod
    @login_required
    def intf_pointage_invalie():
        table = []
        table_admin = []
        if session.get('role') == "admin":
            data = pointage_invalid(session['section'])
            for donnee in data:
                code = donnee[0]
                Nom = donnee[1]
                jour_pointage = donnee[8]
                heure_pointage = donnee[4]
                crenau = f"{donnee[5]}-{donnee[6]}"
                Duree_cours = donnee[7]
                resultat = {
                    'Matricule': code,
                    'Nom': Nom,
                    'heure_pointage': heure_pointage,
                    'crenau': crenau,
                    'jour_pointage': jour_pointage,
                    'Duree_cours': Duree_cours
                }
                table.append(resultat)
        elif session.get('role') == "superadmin":
            data_admin = pointage_admin_invalid()
            for donnee in data_admin:
                code_admin = donnee[0]
                Nom_admin = donnee[1]
                jour_pointage_admin = donnee[8]
                heure_pointage_admin = donnee[4]
                crenau_admin = f"{donnee[5]}-{donnee[6]}"
                Duree_cours_admin = donnee[7]
                resultat = {
                    'Matricule': code_admin,
                    'Nom': Nom_admin,
                    'heure_pointage': heure_pointage_admin,
                    'crenau': crenau_admin,
                    'jour_pointage': jour_pointage_admin,
                    'Duree_cours': Duree_cours_admin
                }
                table_admin.append(resultat)
        return render_template('pointage_invalide.html', active_page='pointage_invalie', resultats=table, resultats_admin=table_admin)

    @staticmethod
    def validation_programme():
        data = pointage_invalid(session['section'])
        employe_id = request.args.get('id') or request.form.get('id')
        if not employe_id:
            flash("Aucun ID d'employé fourni.", "danger")
            return redirect(url_for('intf_pointage_invalie'))

        employe_id = employe_id

        for donnee in data:
            IDemploye = donnee[0]
            date_pointage = f"{donnee[2]} {donnee[6]}"
            idpointeuse = donnee[3]
            jour_pointage = donnee[8]
            Status="Départ enregistré"
            if employe_id == IDemploye:
                if programme_valider(IDemploye, date_pointage, idpointeuse, jour_pointage,Status):
                    flash("Pointage invalide validé et ajouté avec succès !", "success")
                else:
                    flash(date_pointage, "danger")
                break
        else:
            flash("Aucun pointage correspondant trouvé.", "danger")
        return redirect(url_for('intf_pointage_invalie'))

    @staticmethod
    def api_fiche_presence():
        try:
            data_json = request.get_json()
            date_debut = data_json.get('date_debut')
            date_fin = data_json.get('date_fin')
            idemployee = data_json.get('idEmploye')

            if not date_debut or not date_fin:
                return jsonify({'success': False, 'error': 'Les dates sont obligatoires.'}), 400

            section = session['section']
            username = session['username']
            identifiant = session['identifiant']

            if not section or not username or not identifiant:
                return jsonify({'success': False, 'error': 'Session invalide. Veuillez vous reconnecter.'}), 401

            data = generer_presence(date_debut, date_fin, idemployee, section)

            uploads_dir = UPLOADS_DIR
            os.makedirs(uploads_dir, exist_ok=True)

            base_filename = f"Rapport_du_{date_debut}_au_{date_fin}".replace(":", "-").replace("/", "-")
            filename = f"{base_filename}.pdf"
            chemin_pdf = os.path.join(uploads_dir, filename)

            compteur = 1
            while os.path.exists(chemin_pdf):
                filename = f"{base_filename}_{compteur}.pdf"
                chemin_pdf = os.path.join(uploads_dir, filename)
                compteur += 1

            pdfexecut = generer_fiche_presence_pdf(username, identifiant, chemin_pdf, data, date_debut, date_fin)

            if pdfexecut and os.path.exists(chemin_pdf):
                flash("PDF généré avec succès !", "success")
                return jsonify({
                    "success": True,
                    "type": "Présence",
                    "nom": filename,
                    "periode": f"{date_debut} → {date_fin}",
                    "auteur": username,
                    "date": datetime.now().strftime("%Y-%m-%d %H:%M")
                }), 200
            flash("Erreur lors de la génération du PDF", "danger")
            return jsonify({'success': False, 'error': 'Erreur lors de la génération du PDF'}), 500

        except Exception as e:
            print("❌ Erreur dans /api/fiche_presence :", str(e))
            return jsonify({'success': False, 'error': str(e)}), 500

    @staticmethod
    def api_fiche_presence_admin():
        try:
            data_admin_json = request.get_json()
            date_debut = data_admin_json.get('date_admin_debut')
            date_fin = data_admin_json.get('date_admin_fin')
            idemployee = data_admin_json.get('employeeid_admin')
            sectionid=data_admin_json.get('section_admin')

            if not date_debut or not date_fin:
                return jsonify({'success': False, 'error': 'Les dates sont obligatoires.'}), 400

            username = session['username']
            identifiant = session['identifiant']

            if not username or not identifiant:
                return jsonify({'success': False, 'error': 'Session invalide. Veuillez vous reconnecter.'}), 401

            try:
                sectionid = int(sectionid) if sectionid is not None and str(sectionid).strip() != '' else None
                idemployee = str(idemployee) if idemployee is not None and str(idemployee).strip() != '' else None
            except (ValueError, TypeError):
                sectionid = None
                idemployee=None

            if sectionid == 0:
                idemployee = idemployee if idemployee is not None else session.get('identifiant')
                data = generer_presence_idemployee(date_debut, date_fin, idemployee)
            elif sectionid is not None and idemployee is not None:
                data = generer_presence(date_debut, date_fin, idemployee, sectionid)
            elif sectionid!= 0 and idemployee is None:
                sectionid = sectionid if sectionid is not None else session.get('section')
                data = generer_presence_idsection(date_debut, date_fin, sectionid)
            else:
                return jsonify({'success': False, 'error': 'Veuillez fournir soit un ID d\'employé, soit un ID de section.'}), 400

            uploads_dir = UPLOADS_DIR
            os.makedirs(uploads_dir, exist_ok=True)
            base_filename = f"fichePresence_{date_debut}_au_{date_fin}".replace(":", "-").replace("/", "-")
            filename = f"{base_filename}.pdf"
            chemin_pdf = os.path.join(uploads_dir, filename)
            compteur = 1
            while os.path.exists(chemin_pdf):
                filename = f"{base_filename}_{compteur}.pdf"
                chemin_pdf = os.path.join(uploads_dir, filename)
                compteur += 1

            pdfexecut = generer_fiche_presence_pdf(username, identifiant, chemin_pdf, data, date_debut, date_fin)

            if pdfexecut and os.path.exists(chemin_pdf):
                flash("PDF généré avec succès !", "success")
                return jsonify({
                    "success": True,
                    "type": "Présence",
                    "nom": filename,
                    "periode": f"{date_debut} → {date_fin}",
                    "auteur": username,
                    "date": datetime.now().strftime("%Y-%m-%d %H:%M")
                }), 200

            return jsonify({'success': False, 'error': 'Erreur lors de la génération du PDF'}), 500

        except Exception as e:
            print("❌ Erreur dans /api/fiche_presence_admin :", str(e))
            return jsonify({'success': False, 'error': str(e)}), 500

    @staticmethod
    @login_required
    def telecharger_rapport(nom):
        chemin = chemin_rapport(nom)
        if chemin and os.path.exists(chemin):
          return send_file(chemin, as_attachment=True)
        return "Fichier non trouvé", 404

    @staticmethod
    @login_required
    def imprimer_rapport(nom):
        chemin = chemin_rapport(nom)
        if chemin and os.path.exists(chemin):
            return send_file(chemin)
        return "Fichier non trouvé", 404

    @staticmethod
    @login_required
    def supprimer_rapport(nom):
        chemin = chemin_rapport(nom)
        if chemin and os.path.exists(chemin):
            os.remove(chemin)
            return jsonify({"success": True})
        return jsonify({"error": "Fichier introuvable"}), 404

    @staticmethod
    @login_required
    def liste_rapports():
        uploads_dir = UPLOADS_DIR
        # Le dossier n'existe pas tant qu'aucun rapport n'a été généré.
        os.makedirs(uploads_dir, exist_ok=True)
        uploads_list = sorted(os.listdir(uploads_dir), reverse=True)
        base_list = read_raports(session['username'])
        fichiers_base = {os.path.basename(row[0]) for row in base_list} if base_list else set()
        uploads_list = [f for f in uploads_list if f in fichiers_base]
        fichiers = []
        for nom in uploads_list:
            if nom.endswith(".pdf"):
                type_rapport = "Présence" if "presence" in nom.lower() else "Absence"
                fichiers.append({
                    "nom": nom,
                    "type": type_rapport,
                    "auteur": session['username'],
                    "date": datetime.fromtimestamp(
                        os.path.getctime(os.path.join(uploads_dir, nom))
                    ).strftime("%d-%m-%Y %H:%M")
                })
        return jsonify(fichiers)

    @staticmethod
    @login_required
    def intf_rapports():
         table=[]
         for userall in read_matricule():
             lectureid={
                 'Code':userall[0],
                 'Nom':userall[1]
             }
             table.append(lectureid)
         sections = read_idsection() or []
         return render_template('rapport.html', active_page='rapports',all_user=table, sections=sections)

    @staticmethod
    @login_required
    def intf_appareils(rapport_transfert=None):
        idsection= read_idsection()
        data= read_data_pointeuse()
        table_pointeuse=[]
        for donne in data:
            info_pointeuse={
                'Nom':donne[0],
                'etat':donne[6],
                'Model':donne[1],
                'AdresseIP':donne[3],
                'Emplacement':donne[2],
                'Serie':donne[4],
                'Type':donne[5]
            }
            table_pointeuse.append(info_pointeuse)
        try:
            pointeuses_transfert = TransfertUtilisateurs().pointeuses()
        except ErreurTransfert:
            pointeuses_transfert = []
        return render_template('materiel.html', active_page='appareils',resultats=table_pointeuse,sections=idsection,
                               pointeuses_transfert=pointeuses_transfert, rapport_transfert=rapport_transfert)

    @staticmethod
    @login_required
    def transfert_utilisateurs():
        """Copie les utilisateurs (identifiants, cartes, empreintes en option)
        d'une pointeuse vers les autres. Réservé au superadmin."""
        if (session.get('role') or '').lower() != 'superadmin':
            flash("Accès refusé : vous n'avez pas les droits nécessaires.", "danger")
            return redirect(url_for('index'))

        service = TransfertUtilisateurs()
        try:
            # Seules les adresses déclarées dans la table pointeuse sont
            # acceptées : le formulaire ne peut pas viser une autre machine.
            connues = {ip: nom for _, nom, ip, _ in service.pointeuses()}
            source = request.form.get('source', '')
            cibles = [(connues[ip], ip) for ip in request.form.getlist('cibles') if ip in connues and ip != source]
            if source not in connues:
                raise ErreurTransfert("Choisissez la pointeuse source.")
            if not cibles:
                raise ErreurTransfert("Choisissez au moins une pointeuse cible.")
            lus, bilans = service.transferer(source, cibles, request.form.get('empreintes') == 'on')
        except ErreurTransfert as erreur:
            flash(f"Transfert impossible : {erreur}", "danger")
            return redirect(url_for('intf_appareils'))

        en_erreur = sum(1 for b in bilans if b.erreurs)
        flash(
            f"Transfert terminé : {lus} utilisateur(s) lu(s) sur {connues[source]}, "
            f"{len(bilans)} pointeuse(s) traitée(s)" + (f", {en_erreur} avec des erreurs." if en_erreur else "."),
            "warning" if en_erreur else "success",
        )
        return WebController.intf_appareils({'source': connues[source], 'lus': lus, 'bilans': bilans})

    @staticmethod
    def enregistrement_appareils():
        pointeuseN = request.form['pointeuseN']
        pointeuseM = request.form['pointeuseM']
        pointeuseP = request.form['pointeuseP']
        Adresseip = request.form['Adresseip']
        pointeuseSerie = request.form['pointeuseSerie']
        pointeuseType = request.form['pointeuseType']
        creat_data_pointeuse(pointeuseN, pointeuseM, pointeuseP, Adresseip,pointeuseSerie, pointeuseType)
        flash("Appareil enregistré avec succès !", "success")
        return redirect(url_for('intf_appareils'))

    @staticmethod
    @login_required
    def intf_Parametres():
        return render_template('parametre.html', active_page='parametres')

    @staticmethod
    @login_required
    def Programme_Enrollement():
        code_utilisateur = request.form.get('user_id', '').strip()
        utilisateur = request.form.get('name_user', '').strip()
        type_enrolement = request.form.get('enrollment_type')

        if not code_utilisateur or not utilisateur:
            flash("Sélectionnez un employé avant de lancer l'enrôlement.", "danger")
            return redirect(url_for('intf_employee'))

        if type_enrolement == 'fingerprint':
            succes = enroler_utilisateur(
                uid=None,
                user_id=code_utilisateur,
                name=utilisateur,
                finger_index=0,
            )
        elif type_enrolement == 'card':
            numero_carte = request.form.get('card_number', '').strip()
            if not numero_carte.isdigit() or not 1 <= int(numero_carte) <= 4294967295:
                flash("Saisissez un numéro de carte valide.", "danger")
                return redirect(url_for('intf_employee'))
            succes = enroler_carte(
                user_id=code_utilisateur,
                name=utilisateur,
                card_number=int(numero_carte),
            )
        else:
            flash("Choisissez un type d'enrôlement valide.", "danger")
            return redirect(url_for('intf_employee'))

        if succes:
            libelle = "carte" if type_enrolement == 'card' else "empreinte"
            flash(f"{libelle.capitalize()} enrôlée pour {utilisateur}.", "success")
        else:
            flash(f"Échec de l'enrôlement pour {utilisateur}. Vérifiez la connexion à la pointeuse.", "danger")
        return redirect(url_for('intf_employee'))

    @staticmethod
    @login_required
    def lister_utilisateurs():
        idrole=read_idrole()
        idsection= read_idsection()
        data=read_utilisateur()
        table = []
        if data is not None:
            for donnee in data:
                information = {
                    'id': donnee[0],
                    'Nom': donnee[1],
                    'Email': donnee[2],
                    'Motpass': donnee[3],
                    'role': donnee[4],
                    'section': donnee[5]
                }
                table.append(information)
        return render_template('utilisateurs.html',utilisateurs=table,roles=idrole, sections=idsection, active_page='utilisateurs')

    @staticmethod
    def ajouter_utilisateur():
        if request.method == 'POST':
            NomUtilisateur = request.form['nomuser']
            EmailUtilisateur = request.form['Email']
            RoleUtilisateur = int(request.form['role'])
            SectionUtilisateur = int(request.form['section'])
            passUtilisateur = request.form['pass']
            cret_User(NomUtilisateur, EmailUtilisateur,passUtilisateur, RoleUtilisateur, SectionUtilisateur)
        return redirect(url_for('lister_utilisateurs'))

    @staticmethod
    def logout():
        session.clear()
        flash("Déconnexion réussie", "success")
        return redirect(url_for('login'))

    @staticmethod
    def api_eduflow():
        return api_programme()

    # Les enseignants consultent leur emploi du temps dans l'application
    # mobile : la page de gestion et l'import sont réservés à l'administration.
    @staticmethod
    def _gestion_emploi_du_temps_interdite():
        if not session.get('connecter'):
            return redirect(url_for('login'))
        if (session.get('role') or '').lower() == 'professeur':
            flash("Accès refusé : vous n'avez pas les droits nécessaires.", "danger")
            return redirect(url_for('index'))
        return None

    @staticmethod
    def _page_emploi_du_temps(erreurs_import=None, code=200):
        # Une base illisible s'affiche comme telle, pas comme un emploi du
        # temps vide.
        try:
            cours, erreur_lecture = EmploiDuTempsService().lister(), None
        except ErreurImport as erreur:
            cours, erreur_lecture = [], str(erreur)
        return render_template(
            'emploi_du_temps.html',
            active_page='emploi_du_temps',
            cours=cours,
            enseignants=len({c['matricule'] for c in cours}),
            erreurs_import=erreurs_import or [],
            erreur_lecture=erreur_lecture,
        ), code

    @staticmethod
    def intf_emploi_du_temps():
        refus = WebController._gestion_emploi_du_temps_interdite()
        if refus:
            return refus
        return WebController._page_emploi_du_temps()

    @staticmethod
    def importer_emploi_du_temps():
        refus = WebController._gestion_emploi_du_temps_interdite()
        if refus:
            return refus
        fichier = request.files.get('fichier')
        if not fichier or not fichier.filename:
            flash("Choisissez un fichier à importer.", "danger")
            return redirect(url_for('intf_emploi_du_temps'))

        service = EmploiDuTempsService()
        try:
            lignes = service.lire_fichier(fichier.filename, fichier.read())
            cours = service.valider(lignes, request.form.get('section', ''))
            bilan = service.importer(cours)
        except ErreurImport as erreur:
            flash(str(erreur), "danger")
            return WebController._page_emploi_du_temps(erreur.erreurs, 400)

        flash(
            f"Emploi du temps importé : {bilan['ajoutes']} cours ajouté(s), "
            f"{bilan['mis_a_jour']} mis à jour.",
            "success",
        )
        return redirect(url_for('intf_emploi_du_temps'))

    @staticmethod
    def modele_emploi_du_temps():
        refus = WebController._gestion_emploi_du_temps_interdite()
        if refus:
            return refus
        # BOM UTF-8 : Excel ouvre ainsi les accents correctement.
        return Response(
            '\ufeff' + MODELE_CSV,
            mimetype='text/csv',
            headers={'Content-Disposition': 'attachment; filename=modele_emploi_du_temps.csv'},
        )

    ROUTES = (
        ("/login", "login", ("GET", "POST")),
        ("/login_prof", "login_prof", ("GET", "POST")),
        ("/", "index", None),
        ("/employee", "enregistrement", ("POST",)),
        ("/api/dashboard", "dashboard_data", ("GET",)),
        ("/api/horair_calculer", "horair_calculer", ("GET",)),
        ("/api/dashboard_admin", "dashboard_admin", ("GET",)),
        ("/historique-activites", "intf_historique", None),
        ("/employee", "intf_employee", None),
        ("/presence", "intf_presence", None),
        ("/pointage_invalie", "intf_pointage_invalie", None),
        ("/validation_pointage", "validation_programme", ("GET",)),
        ("/api/fiche_presence", "api_fiche_presence", ("POST",)),
        ("/api/fiche_presence_admin", "api_fiche_presence_admin", ("POST",)),
        ("/telechargement/<nom>", "telecharger_rapport", None),
        ("/impression/<nom>", "imprimer_rapport", None),
        ("/suppression/<nom>", "supprimer_rapport", ("DELETE",)),
        ("/api/liste_rapports", "liste_rapports", None),
        ("/rapports", "intf_rapports", None),
        ("/appareils", "intf_appareils", None),
        ("/add-device", "enregistrement_appareils", ("POST",)),
        ("/pointeuses/transfert", "transfert_utilisateurs", ("POST",)),
        ("/parametres", "intf_Parametres", None),
        ("/enrolement", "Programme_Enrollement", ("POST",)),
        ("/utilisateurs", "lister_utilisateurs", None),
        ("/utilisateurs/ajouter", "ajouter_utilisateur", ("GET", "POST")),
        ("/logout", "logout", None),
        ("/api/emploi_du_temps", "api_eduflow", ("GET",)),
        ("/emploi-du-temps", "intf_emploi_du_temps", ("GET",)),
        ("/emploi-du-temps/importer", "importer_emploi_du_temps", ("POST",)),
        ("/emploi-du-temps/modele.csv", "modele_emploi_du_temps", ("GET",)),
    )

    @classmethod
    def register_routes(cls, flask_app):
        for rule, endpoint, methods in cls.ROUTES:
            flask_app.add_url_rule(
                rule,
                endpoint=endpoint,
                view_func=getattr(cls, endpoint),
                methods=methods,
            )

login = WebController.login
login_prof = WebController.login_prof
index = WebController.index
enregistrement = WebController.enregistrement
dashboard_data = WebController.dashboard_data
horair_calculer = WebController.horair_calculer
dashboard_admin = WebController.dashboard_admin
intf_historique = WebController.intf_historique
intf_employee = WebController.intf_employee
intf_presence = WebController.intf_presence
intf_pointage_invalie = WebController.intf_pointage_invalie
validation_programme = WebController.validation_programme
api_fiche_presence = WebController.api_fiche_presence
api_fiche_presence_admin = WebController.api_fiche_presence_admin
telecharger_rapport = WebController.telecharger_rapport
imprimer_rapport = WebController.imprimer_rapport
supprimer_rapport = WebController.supprimer_rapport
liste_rapports = WebController.liste_rapports
intf_rapports = WebController.intf_rapports
intf_appareils = WebController.intf_appareils
enregistrement_appareils = WebController.enregistrement_appareils
transfert_utilisateurs = WebController.transfert_utilisateurs
intf_Parametres = WebController.intf_Parametres
Programme_Enrollement = WebController.Programme_Enrollement
lister_utilisateurs = WebController.lister_utilisateurs
ajouter_utilisateur = WebController.ajouter_utilisateur
logout = WebController.logout
api_eduflow = WebController.api_eduflow
intf_emploi_du_temps = WebController.intf_emploi_du_temps
importer_emploi_du_temps = WebController.importer_emploi_du_temps
modele_emploi_du_temps = WebController.modele_emploi_du_temps


class WebApplicationFactory:
    def __init__(self, application_factory=ApplicationFactory):
        self._application_factory = application_factory

    def create_app(self, configuration=None):
        flask_app = self._application_factory(configuration).create_app()
        flask_app.before_request(WebSession.before_request)
        flask_app.context_processor(WebSession.injecter_variables_globales)
        WebController.register_routes(flask_app)
        return flask_app


web_application_factory = WebApplicationFactory()
create_app = web_application_factory.create_app
app = create_app()

def lancer_flask():
    app.run(
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "5000")),
        debug=False,
        use_reloader=False,
        threaded=True
    )


class ApiBureau:
    """Fonctions appelables depuis la page dans la fenêtre de bureau
    (window.pywebview.api.…).

    Les attributs commencent par « _ » : pywebview expose à la page tout ce
    qui n'en a pas, en parcourant chaque objet. Il explorait ainsi la fenêtre
    Windows elle-même (récursion infinie, erreurs « UI thread » en boucle).
    """

    def __init__(self):
        self._fenetre = None
        self._quitter_demande = False

    def quitter(self):
        # Fermer la croix masque seulement la fenêtre ; ceci arrête vraiment Divix.
        self._quitter_demande = True
        threading.Thread(target=self._fenetre.destroy, daemon=True).start()


if __name__ == '__main__':
    import logging
    import webview
    from programme.bureau import attendre_serveur, deja_lance, demander_affichage, ecouter_demandes

    # --demarrage : lancé par Windows à l'ouverture de session, fenêtre masquée.
    au_demarrage = "--demarrage" in sys.argv
    port = int(os.getenv("PORT", "5000"))

    if deja_lance():
        # Divix tourne déjà : on lui demande seulement de réafficher sa fenêtre.
        demander_affichage()
        sys.exit(0)

    if getattr(sys, "frozen", False):
        # Une ligne par page affichée rendrait le journal illisible.
        logging.getLogger("werkzeug").setLevel(logging.WARNING)

    demarrer_services()
    threading.Thread(target=lancer_flask, name="serveur-web", daemon=True).start()
    attendre_serveur(port)

    api = ApiBureau()
    fenetre = webview.create_window(
        "Divix Biometric",
        f"http://127.0.0.1:{port}",
        js_api=api,
        width=1400,
        height=850,
        min_size=(1000, 650),
        hidden=au_demarrage,
    )
    api._fenetre = fenetre

    def a_la_fermeture():
        # La croix masque la fenêtre : la synchronisation des pointeuses
        # continue. « Quitter Divix » (menu utilisateur) arrête tout.
        if api._quitter_demande:
            return True
        threading.Thread(target=fenetre.hide, daemon=True).start()
        return False

    def afficher():
        fenetre.show()
        fenetre.restore()

    fenetre.events.closing += a_la_fermeture
    ecouter_demandes(afficher)
    webview.start()
