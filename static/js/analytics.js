document.addEventListener('DOMContentLoaded', function() {
    // Initialize the charts
    const charts = {
        attendanceTrend: new Chart(document.getElementById('attendance-trend').getContext('2d'), {
            type: 'line',
            data: {
                labels: [],
                datasets: [{
                    label: 'Checked In',
                    data: [],
                    borderColor: '#198754',
                    backgroundColor: '#19875420'
                }, {
                    label: 'Late Check-In',
                    data: [],
                    borderColor: '#ffc107',
                    backgroundColor: '#ffc10720'
                }, {
                    label: 'Not Checked In',
                    data: [],
                    borderColor: '#dc3545',
                    backgroundColor: '#dc354520'
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    title: {
                        display: true,
                        text: 'Attendance Trend'
                    }
                },
                scales: {
                    y: {
                        beginAtZero: true,
                        ticks: {
                            stepSize: 1
                        }
                    }
                }
            }
        }),

        topAbsentees: new Chart(document.getElementById('top-absentees').getContext('2d'), {
            type: 'bar',
            data: {
                labels: [],
                datasets: [{
                    label: 'Absences',
                    data: [],
                    backgroundColor: '#dc3545'
                }]
            },
            options: {
                indexAxis: 'y',
                responsive: true,
                maintainAspectRatio: false
            }
        }),

        studentStats: new Chart(document.getElementById('student-stats').getContext('2d'), {
            type: 'bar',
            data: {
                labels: [],
                datasets: [{
                    label: 'Attendance %',
                    data: [],
                    backgroundColor: '#0d6efd'
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    y: {
                        beginAtZero: true,
                        max: 100,
                        ticks: {
                            callback: value => value + '%'
                        }
                    }
                }
            }
        }),

        classStats: new Chart(document.getElementById('class-stats').getContext('2d'), {
            type: 'radar',
            data: {
                labels: ['Check-In Rate %', 'On-time %', 'Late for Exam %', 'No Show %'],
                datasets: []
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    r: {
                        beginAtZero: true,
                        max: 100,
                        ticks: {
                            stepSize: 20
                        }
                    }
                }
            }
        })
    };

    // Event handlers for filters
    const filters = document.getElementById('analytics-filter');
    filters.querySelectorAll('select, input').forEach(element => {
        element.addEventListener('change', loadData);
    });

    // Toggle between chart and table views
    document.querySelectorAll('[data-view]').forEach(button => {
        button.addEventListener('click', function() {
            const view = this.dataset.view;
            const card = this.closest('.card');
            
            // Update buttons
            card.querySelectorAll('[data-view]').forEach(btn => {
                btn.classList.remove('active');
            });
            this.classList.add('active');
            
            // Show/hide views
            card.querySelector('.chart-view').classList.toggle('d-none', view !== 'chart');
            card.querySelector('.table-view').classList.toggle('d-none', view !== 'table');
        });
    });

    async function loadData() {
        const params = new URLSearchParams({
            class: filters.querySelector('[name="class"]').value,
            period: filters.querySelector('[name="period"]').value,
            date: filters.querySelector('[name="date"]').value
        });

        try {
            const response = await fetch(`/api/analytics?${params}`);
            const data = await response.json();
            
            if (!data.ok) {
                throw new Error(data.error);
            }

            updateDashboard(data);
        } catch (error) {
            console.error('Failed to load analytics:', error);
            // Show error message to user
            alert('Failed to load analytics data. Please try again.');
        }
    }

    function updateDashboard(data) {
        // Update overview cards
        document.getElementById('total-students').textContent = data.overview.totalStudents;
        document.getElementById('avg-attendance').textContent = data.overview.avgAttendance + '%';
        document.getElementById('late-arrivals').textContent = data.overview.lateArrivals;
        document.getElementById('total-absences').textContent = data.overview.totalAbsences;

        // Update attendance trend chart
        charts.attendanceTrend.data.labels = data.trend.dates;
        charts.attendanceTrend.data.datasets[0].data = data.trend.present;
        charts.attendanceTrend.data.datasets[1].data = data.trend.late;
        charts.attendanceTrend.data.datasets[2].data = data.trend.absent;
        charts.attendanceTrend.update();

        // Update top absentees chart
        charts.topAbsentees.data.labels = data.topAbsentees.map(s => s.name);
        charts.topAbsentees.data.datasets[0].data = data.topAbsentees.map(s => s.absences);
        charts.topAbsentees.update();

        // Update student stats
        charts.studentStats.data.labels = data.studentStats.map(s => s.name);
        charts.studentStats.data.datasets[0].data = data.studentStats.map(s => s.attendance);
        charts.studentStats.update();

        // Update student stats table
        const tableBody = document.getElementById('student-stats-table');
        tableBody.innerHTML = data.studentStats.map(student => `
            <tr>
                <td>${student.name}</td>
                <td>${student.present}</td>
                <td>${student.late}</td>
                <td>${student.absent}</td>
                <td>${student.attendance}%</td>
            </tr>
        `).join('');

        // Update session stats
        charts.classStats.data.datasets = data.classStats.map(session => ({
            label: session.name,
            data: [session.attendance, session.onTime, session.late, session.absent],
            fill: true
        }));
        charts.classStats.update();
    }

    // Load initial data
    loadData();
});