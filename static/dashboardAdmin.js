async function loadDashboardData() {
    try {
        const response = await fetch('/api/dashboard_admin');
        
        if (!response.ok) {
            throw new Error('Erreur lors du chargement des données');
        }
        
        const result = await response.json();
        
        if (!result.success) {
            throw new Error(result.error || 'Erreur inconnue');
        }
        
        dernieresDonnees = result;

        // Mise à jour des statistiques
        updateStatistics(result);
        
        // Mise à jour de l'activité récente
        updateRecentActivity(result.activite_recentes);
        
        // Mise à jour des graphiques
        updateCharts(result);
        
    } catch (error) {
        console.error('Erreur:', error);
        showErrorNotification('Impossible de charger les données du dashboard');
    }
}

// Fonction pour mettre à jour les statistiques
function updateStatistics(data) {
    const totalEmployes = data.total_employes || 0;
    
    // Statistiques du jour
    const totalPresents = data.total_presents || 0;
    const totalAbsents = data.total_absents || 0;
    const totalRetard = data.total_retard || 0;
    
    // Statistiques du mois
    const employesActifsMois = data.employes_actifs_mois || 0;
    const joursTravillesMois = data.jours_travailles_mois || 0;
    const employesRetardMois = data.employes_retard_mois || 0;
    // Absences du mois = employés jamais pointés ce mois-ci.
    // (auparavant la carte affichait le nombre de jours travaillés)
    const absencesMois = Math.max(totalEmployes - employesActifsMois, 0);
    
    // Mise à jour des compteurs du jour
    animateCounter('dash_presents-count', totalPresents);
    animateCounter('dash_absents-count', totalAbsents);
    animateCounter('dash_retard-count', totalRetard);
    animateCounter('dash_total-eleves', totalEmployes);
    
    // Mise à jour des compteurs du mois
    animateCounter('dash_presence-mois-count', employesActifsMois);
    animateCounter('dash_absence-mois-count', absencesMois >= 0 ? absencesMois : 0);
    animateCounter('dash_retard-mois-count', employesRetardMois);
    
    // Mise à jour des barres de progression (aujourd'hui)
    const presentPercentage = totalEmployes > 0 ? (totalPresents / totalEmployes) * 100 : 0;
    const absentPercentage = totalEmployes > 0 ? (totalAbsents / totalEmployes) * 100 : 0;
    const retardPercentage = totalEmployes > 0 ? (totalRetard / totalEmployes) * 100 : 0;
    
    updateProgressBar('dash_bar-present', presentPercentage);
    updateProgressBar('dash_bar-absent', absentPercentage);
    updateProgressBar('dash_bar-retard', retardPercentage);
    updateProgressBar('dash_total-eleves-bar', 100);
    
    // Mise à jour des barres de progression (mois)
    const maxPresencesMois = joursTravillesMois * totalEmployes;
    const presenceMoisPercentage = maxPresencesMois > 0 ? (employesActifsMois / maxPresencesMois) * 100 : 0;
    const absenceMoisPercentage = totalEmployes > 0 ? (absencesMois / totalEmployes) * 100 : 0;
    const retardMoisPercentage = maxPresencesMois > 0 ? (employesRetardMois / maxPresencesMois) * 100 : 0;
    
    updateProgressBar('dash_bar-presence-mois', presenceMoisPercentage);
    updateProgressBar('dash_bar-absence-mois', absenceMoisPercentage);
    updateProgressBar('dash_bar-retard-mois', retardMoisPercentage);
}

// Fonction pour animer les compteurs
function animateCounter(elementId, targetValue) {
    const element = document.getElementById(elementId);
    if (!element) return;
    
    const duration = 1000; // 1 seconde
    const startValue = parseInt(element.textContent) || 0;
    const startTime = performance.now();
    
    function update(currentTime) {
        const elapsed = currentTime - startTime;
        const progress = Math.min(elapsed / duration, 1);
        
        const currentValue = Math.floor(startValue + (progress * (targetValue - startValue)));
        element.textContent = currentValue;
        
        if (progress < 1) {
            requestAnimationFrame(update);
        } else {
            element.textContent = targetValue;
        }
    }
    
    requestAnimationFrame(update);
}

// Fonction pour mettre à jour les barres de progression
function updateProgressBar(elementId, percentage) {
    const element = document.getElementById(elementId);
    if (!element) return;
    
    const clampedPercentage = Math.min(Math.max(percentage, 0), 100);
    element.style.width = clampedPercentage + '%';
    element.setAttribute('aria-valuenow', clampedPercentage.toFixed(0));
}

// Activité récente : une ligne de tableau par pointage (initiales, section,
// date, statut), comme dans le modèle Backoffice.
function updateRecentActivity(activities) {
    const corps = document.getElementById('dash_recent-activity-list');
    if (!corps) return;
    corps.innerHTML = (activities || []).length
        ? activities.map(a => ligneActivite(a.nom, a.date_pointage, a.status, a.section)).join('')
        : '<tr><td colspan="4"><div class="empty-state"><i class="fas fa-inbox"></i>Aucune activité récente</div></td></tr>';
}

function echapper(texte) {
    return String(texte ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

function ligneActivite(nom, date, statut, section) {
    const initiales = String(nom || '?').trim().split(/\s+/).slice(0, 2).map(m => m[0]).join('').toUpperCase();
    const arrivee = String(statut || '').includes('Arrivée');
    const d = date ? new Date(date) : null;
    return `<tr>
        <td><div class="dash-personne"><span class="dash-initiales">${echapper(initiales)}</span><strong>${echapper(nom || 'Employé inconnu')}</strong></div></td>
        <td><span class="dash-puce">${echapper(section || '—')}</span></td>
        <td class="dash-date">${d ? d.toLocaleDateString('fr-FR') + '<br>' + d.toLocaleTimeString('fr-FR', {hour: '2-digit', minute: '2-digit'}) : '—'}</td>
        <td><span class="dash-statut ${arrivee ? 'arrivee' : 'depart'}">${arrivee ? 'Arrivée' : 'Départ'}</span></td>
    </tr>`;
}

// Variables pour les graphiques
let attendanceChart = null;
let attendancePieChart = null;

// Fonction pour mettre à jour les graphiques
function updateCharts(data) {
    updateAttendanceLineChart(data);
    updateAttendancePieChart(data);
}

// Graphique en ligne - Tendance de présence
function updateAttendanceLineChart(data) {
    const ctx = document.getElementById('dash_attendanceChart');
    if (!ctx) return;

    if (attendanceChart) {
        attendanceChart.destroy();
    }

    // Libellés renvoyés par l'API (7 derniers jours), avec repli statique.
    const labels =
        Array.isArray(data.labels) && data.labels.length
            ? data.labels
            : ['Lun', 'Mar', 'Mer', 'Jeu', 'Ven', 'Sam', 'Dim'];
    const chartjs_Presents = data.chartjs_Presents || [];
    const chartjs_absents = data.chartjs_absents || [];
    const chartjs_retard = data.chartjs_retard || [];

    // Barres façon Backoffice : présents en graphite, absents et retards
    // dans les bleus de la charte.
    attendanceChart = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: labels,
            datasets: [
                { label: 'Présents', data: chartjs_Presents, backgroundColor: couleurPrincipale(), borderRadius: 6, maxBarThickness: 22 },
                { label: 'Absents', data: chartjs_absents, backgroundColor: '#3d6dff', borderRadius: 6, maxBarThickness: 22 },
                { label: 'Retards', data: chartjs_retard, backgroundColor: '#a9bdff', borderRadius: 6, maxBarThickness: 22 }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { position: 'top', align: 'end', labels: { color: couleurTexte(), usePointStyle: true, pointStyle: 'rectRounded', boxWidth: 8, padding: 14 } },
                tooltip: { mode: 'index', intersect: false, callbacks: { label: c => `${c.dataset.label} : ${c.parsed.y} employés` } }
            },
            scales: {
                x: { ticks: { color: couleurTexte() }, grid: { display: false } },
                y: { beginAtZero: true, ticks: { precision: 0, color: couleurTexte() }, grid: { color: couleurGrille() }, border: { display: false } }
            }
        }
    });
}

// Graphique circulaire - Répartition des présences
function updateAttendancePieChart(data) {
    const ctx = document.getElementById('dash_attendancePieChart');
    if (!ctx) return;
    
    if (attendancePieChart) {
        attendancePieChart.destroy();
    }
    
    const totalPresents = data.total_presents || 0;
    const totalAbsents = data.total_absents || 0;
    const totalRetard = data.total_retard || 0;
    
    attendancePieChart = new Chart(ctx, {
        type: 'doughnut',
        data: {
            labels: ['Présents', 'Absents', 'Retards'],
            datasets: [{
                data: [totalPresents, totalAbsents, totalRetard],
                backgroundColor: ['#3d6dff','#dc2626','#f59e0b'],
                borderWidth: 0
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            cutout: '62%',
            plugins: {
                legend: {
                    position: 'bottom',
                    labels: { padding: 15, font: { size: 12 }, color: couleurTexte(), usePointStyle: true }
                },
                tooltip: {
                    callbacks: {
                        label: function(context) {
                            const label = context.label || '';
                            const value = context.parsed || 0;
                            const total = context.dataset.data.reduce((a, b) => a + b, 0);
                            const percentage = total > 0 ? ((value / total) * 100).toFixed(1) : 0;
                            return `${label}: ${value} employés (${percentage}%)`;
                        }
                    }
                }
            }
        }
    });
}

// Fonction pour afficher une notification d'erreur
function showErrorNotification(message) {
    if (typeof window.bwToast === 'function') {
        window.bwToast(message, 'danger');
        return;
    }
    console.error(message);
}

// Fonction pour rafraîchir le dashboard
function refreshDashboard() {
    loadDashboardData();
}

// Couleurs d'axes et de légendes dépendant du thème clair/sombre
function couleurTexte() {
    return document.documentElement.getAttribute('data-bs-theme') === 'dark' ? '#9a9fab' : '#6b7180';
}
function couleurPrincipale() {
    return document.documentElement.getAttribute('data-bs-theme') === 'dark' ? '#edf0f7' : '#1c1c1c';
}
function couleurGrille() {
    return document.documentElement.getAttribute('data-bs-theme') === 'dark'
        ? 'rgba(255,255,255,0.08)'
        : 'rgba(15,23,42,0.07)';
}

let dernieresDonnees = null;

// Charger les données au chargement de la page
document.addEventListener('DOMContentLoaded', function() {
    if (!document.getElementById('dashboard-content')) return;
    loadDashboardData();
    setInterval(refreshDashboard, 60 * 1000);
});

// Redessiner les graphiques lors d'un changement de thème
document.addEventListener('bw:theme', function () {
    if (dernieresDonnees) updateCharts(dernieresDonnees);
});
