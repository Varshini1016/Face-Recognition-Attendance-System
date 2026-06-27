// App.js - Face Recognition Attendance System 2.0 Logic

document.addEventListener('DOMContentLoaded', () => {
    // Determine which page is loaded and initialize
    const dashboardPage = document.getElementById('dashboard-page');
    const registerPage = document.getElementById('register-page');
    const scannerPage = document.getElementById('scanner-page');

    if (dashboardPage) {
        initDashboard();
    }
    if (registerPage) {
        initRegister();
    }
    if (scannerPage) {
        initScanner();
    }
});

// --- DASHBOARD PAGE LOGIC ---
function initDashboard() {
    console.log("Initializing Dashboard Analytics...");
    
    // Load and render analytics charts
    fetch('/api/get_analytics')
        .then(response => response.json())
        .then(data => {
            renderTrendsChart(data.dates, data.rates);
            renderDeptChart(data.dept_distribution);
            renderVerChart(data.ver_distribution);
            populateDefaulters(data.defaulters);
        })
        .catch(err => console.error("Error loading analytics: ", err));

    // Load security alerts
    loadSecurityLogs();
    
    // Refresh security logs and dashboard table periodically
    setInterval(() => {
        loadSecurityLogs();
    }, 15000);
}

function renderTrendsChart(labels, data) {
    const ctx = document.getElementById('trendsChart');
    if (!ctx) return;
    
    new Chart(ctx, {
        type: 'line',
        data: {
            labels: labels,
            datasets: [{
                label: 'Attendance Rate (%)',
                data: data,
                borderColor: '#00e5ff',
                backgroundColor: 'rgba(0, 229, 255, 0.05)',
                borderWidth: 3,
                fill: true,
                tension: 0.4,
                pointBackgroundColor: '#00e5ff',
                pointHoverRadius: 7
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false }
            },
            scales: {
                y: {
                    min: 0,
                    max: 100,
                    grid: { color: 'rgba(255, 255, 255, 0.05)' },
                    ticks: { color: '#94a3b8' }
                },
                x: {
                    grid: { display: false },
                    ticks: { color: '#94a3b8' }
                }
            }
        }
    });
}

function renderDeptChart(distribution) {
    const ctx = document.getElementById('deptChart');
    if (!ctx) return;
    
    const labels = Object.keys(distribution);
    const data = Object.values(distribution);
    
    new Chart(ctx, {
        type: 'doughnut',
        data: {
            labels: labels,
            datasets: [{
                data: data,
                backgroundColor: [
                    '#00e5ff',
                    '#0084ff',
                    '#2ecc71',
                    '#9b59b6',
                    '#f1c40f',
                    '#e74c3c'
                ],
                borderWidth: 0
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: {
                    position: 'bottom',
                    labels: { color: '#94a3b8', boxWidth: 12, padding: 15 }
                }
            },
            cutout: '70%'
        }
    });
}

function renderVerChart(distribution) {
    const ctx = document.getElementById('verChart');
    if (!ctx) return;
    
    // Default values if empty
    const labels = Object.keys(distribution).length > 0 ? Object.keys(distribution) : ['Face', 'QR', 'Hybrid'];
    const data = Object.keys(distribution).length > 0 ? Object.values(distribution) : [0, 0, 0];
    
    new Chart(ctx, {
        type: 'bar',
        data: {
            labels: labels,
            datasets: [{
                data: data,
                backgroundColor: 'rgba(0, 229, 255, 0.2)',
                borderColor: '#00e5ff',
                borderWidth: 1.5,
                borderRadius: 6
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false }
            },
            scales: {
                y: {
                    grid: { color: 'rgba(255, 255, 255, 0.05)' },
                    ticks: { color: '#94a3b8', precision: 0 }
                },
                x: {
                    grid: { display: false },
                    ticks: { color: '#94a3b8' }
                }
            }
        }
    });
}

function populateDefaulters(defaulters) {
    const listContainer = document.getElementById('defaulter-list-tbody');
    if (!listContainer) return;
    
    listContainer.innerHTML = '';
    if (defaulters.length === 0) {
        listContainer.innerHTML = `<tr><td colspan="5" style="text-align: center; color: #64748b;">No students below 75% attendance. Great!</td></tr>`;
        return;
    }
    
    defaulters.forEach(student => {
        const tr = document.createElement('tr');
        tr.innerHTML = `
            <td><strong>${student.name}</strong></td>
            <td>${student.roll_number}</td>
            <td>${student.department}</td>
            <td><span class="badge badge-present" style="color: #e74c3c; border-color: rgba(231,76,60,0.2); background: rgba(231,76,60,0.06);">${Math.round(student.attendance_percentage)}%</span></td>
            <td>
                <button class="btn btn-secondary" style="padding: 0.4rem 0.8rem; font-size: 0.8rem;" onclick="sendWarning('${student.roll_number}', this)">
                    <i class="fas fa-paper-plane"></i> Warn
                </button>
            </td>
        `;
        listContainer.appendChild(tr);
    });
}

function sendWarning(rollNumber, buttonElement) {
    buttonElement.disabled = true;
    buttonElement.innerHTML = `<i class="fas fa-spinner fa-spin"></i> Sending...`;
    
    fetch('/api/send_warning_email', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ roll_number: rollNumber })
    })
    .then(res => res.json())
    .then(data => {
        if (data.success) {
            buttonElement.innerHTML = `<i class="fas fa-check"></i> Warned`;
            buttonElement.classList.replace('btn-secondary', 'btn-primary');
            alert(data.message);
        } else {
            buttonElement.disabled = false;
            buttonElement.innerHTML = `<i class="fas fa-exclamation-triangle"></i> Failed`;
            alert("Error sending alert: " + data.message);
        }
    })
    .catch(err => {
        buttonElement.disabled = false;
        buttonElement.innerHTML = `<i class="fas fa-paper-plane"></i> Warn`;
        console.error(err);
    });
}

function loadSecurityLogs() {
    const alertFeed = document.getElementById('security-alert-feed');
    if (!alertFeed) return;
    
    fetch('/api/security_logs')
        .then(res => res.json())
        .then(logs => {
            alertFeed.innerHTML = '';
            if (logs.length === 0) {
                alertFeed.innerHTML = `<p style="text-align: center; color: #64748b; padding: 2rem 0;">No security events logged.</p>`;
                return;
            }
            
            logs.slice(0, 10).forEach(log => {
                const isSpoof = log.event_type === "Spoof Attempt";
                const item = document.createElement('div');
                item.className = `scan-log-item ${isSpoof ? 'anomaly' : ''}`;
                
                // Format timestamp
                const logTime = new Date(log.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
                
                item.innerHTML = `
                    <div class="scan-log-details">
                        <h4 style="color: ${isSpoof ? '#e74c3c' : '#f1c40f'}">
                            <i class="${isSpoof ? 'fas fa-mask' : 'fas fa-user-slash'}"></i> ${log.event_type}
                        </h4>
                        <p>${log.snapshot_path ? `<a href="${log.snapshot_path}" target="_blank" style="color:#00e5ff; text-decoration:none;"><i class="fas fa-image"></i> View Snapshot</a>` : 'No snapshot'}</p>
                    </div>
                    <div class="scan-log-time">${logTime}</div>
                `;
                alertFeed.appendChild(item);
            });
        })
        .catch(err => console.error("Error loading security logs: ", err));
}

// --- REGISTRATION PAGE LOGIC ---
function initRegister() {
    console.log("Initializing Registration Panel...");
    
    const form = document.getElementById('student-reg-form');
    const submitBtn = document.getElementById('submit-reg-btn');
    const regStep1 = document.getElementById('registration-step-1');
    const regStep2 = document.getElementById('registration-step-2');
    const regStatus = document.getElementById('registration-status-box');
    
    form.addEventListener('submit', (e) => {
        e.preventDefault();
        
        const rollNumber = document.getElementById('reg_roll').value.trim();
        const name = document.getElementById('reg_name').value.trim();
        const department = document.getElementById('reg_dept').value;
        const email = document.getElementById('reg_email').value.trim();
        
        if (!rollNumber || !name || !department) {
            alert("Please fill in all required fields.");
            return;
        }
        
        submitBtn.disabled = true;
        submitBtn.innerHTML = `<i class="fas fa-spinner fa-spin"></i> Submitting Info...`;
        
        // Step 1: Send metadata to SQLite
        fetch('/api/register_student', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                roll_number: rollNumber,
                name: name,
                department: department,
                email: email
            })
        })
        .then(res => res.json())
        .then(data => {
            if (data.success) {
                // Show Step 2: Camera Capture
                regStep1.style.display = 'none';
                regStep2.style.display = 'block';
                
                // Set student details in Step 2 header
                document.getElementById('capturing-student-name').innerText = name;
                document.getElementById('capturing-student-roll').innerText = rollNumber;
                
                // Show QR code container
                document.getElementById('qr-code-img').src = `/static/qr_codes/${rollNumber}.png`;
                document.getElementById('qr-download-link').href = `/static/qr_codes/${rollNumber}.png`;
                
                // Trigger backend webcam photo capture loop
                startWebcamPhotoCapture(rollNumber);
            } else {
                submitBtn.disabled = false;
                submitBtn.innerHTML = `Register Student`;
                alert("Registration failed: " + data.message);
            }
        })
        .catch(err => {
            submitBtn.disabled = false;
            submitBtn.innerHTML = `Register Student`;
            console.error(err);
            alert("Error communicating with server.");
        });
    });
}

function startWebcamPhotoCapture(rollNumber) {
    const progressFill = document.getElementById('capture-progress-fill');
    const progressText = document.getElementById('capture-progress-text');
    const capturedGrid = document.getElementById('captured-faces-preview-grid');
    const completeBtn = document.getElementById('capture-complete-btn');
    
    progressFill.style.width = '10%';
    progressText.innerText = 'Initializing camera and scanning for faces...';
    
    // Trigger backend photo taker API
    fetch(`/api/capture_photos/${rollNumber}`, {
        method: 'POST'
    })
    .then(res => res.json())
    .then(data => {
        if (data.success) {
            progressFill.style.width = '100%';
            progressText.innerText = 'Completed! 15 face samples saved. Face model trained successfully.';
            progressText.style.color = '#2ecc71';
            
            // Pop some mock snapshots into the preview grid
            capturedGrid.innerHTML = '';
            for (let i = 1; i <= 5; i++) {
                const item = document.createElement('div');
                item.className = 'captured-face-item';
                item.innerHTML = `<img src="/static/unknown_faces/placeholder.png" onerror="this.src='https://placehold.co/100?text=Face+${i}'" alt="Captured ${i}">`;
                capturedGrid.appendChild(item);
            }
            
            completeBtn.style.display = 'inline-flex';
        } else {
            progressFill.style.backgroundColor = '#e74c3c';
            progressText.innerText = "Error: " + data.message;
            progressText.style.color = '#e74c3c';
            
            // Add retry button
            const retryBtn = document.createElement('button');
            retryBtn.className = 'btn btn-primary';
            retryBtn.style.marginTop = '1rem';
            retryBtn.innerText = 'Retry Face Capture';
            retryBtn.onclick = () => {
                retryBtn.remove();
                startWebcamPhotoCapture(rollNumber);
            };
            progressText.parentNode.appendChild(retryBtn);
        }
    })
    .catch(err => {
        console.error(err);
        progressFill.style.backgroundColor = '#e74c3c';
        progressText.innerText = "Error communicating with camera.";
        progressText.style.color = '#e74c3c';
    });
}

// --- SCANNER HUD LOGIC ---
function initScanner() {
    console.log("Initializing Webcam Scanner HUD...");
    
    const logsContainer = document.getElementById('scanner-live-logs');
    if (!logsContainer) return;
    
    // Periodically fetch new records to show under "recently marked"
    setInterval(() => {
        fetch('/api/get_analytics')
            .then(res => res.json())
            .then(data => {
                // Fetch recent logs
                fetch('/')
                    .then(response => response.text())
                    .then(html => {
                        // Extract logs from DOM or load logs separately
                        loadRecentScannerLogs();
                    });
            });
    }, 5000);
    
    loadRecentScannerLogs();
}

function loadRecentScannerLogs() {
    const logsContainer = document.getElementById('scanner-live-logs');
    if (!logsContainer) return;
    
    fetch('/api/attendance_logs')
        .then(res => res.json())
        .then(logs => {
            logsContainer.innerHTML = '';
            if (logs.length === 0) {
                logsContainer.innerHTML = `<p style="text-align: center; color: #64748b; padding: 2rem 0;">No attendance logs yet today.</p>`;
                return;
            }
            
            // Show only the 10 most recent logs
            logs.slice(0, 10).forEach(log => {
                const item = document.createElement('div');
                item.className = 'scan-log-item';
                
                let badgeClass = 'badge-method-face';
                if (log.verification_method === 'QR') badgeClass = 'badge-method-qr';
                if (log.verification_method === 'Hybrid') badgeClass = 'badge-method-hybrid';
                
                item.innerHTML = `
                    <div class="scan-log-details">
                        <h4>${log.name}</h4>
                        <p>ID: ${log.roll_number} | <span class="badge ${badgeClass}">${log.verification_method}</span></p>
                    </div>
                    <div class="scan-log-time" style="text-align: right;">
                        <div>${log.time}</div>
                        <div style="font-size: 0.65rem; color: #2ecc71;">${log.status}</div>
                    </div>
                `;
                logsContainer.appendChild(item);
            });
        })
        .catch(err => console.error("Error loading scanner logs: ", err));
}
