/**
 * dashboard.js  -  Study Efficiency Tracker
 * FRONTEND JavaScript  |  loaded by app.py via load_js()
 *
 * 1. startRefreshCountdown()  - shrinking blue bar counting down to next auto-refresh
 * 2. animateLiveDot()         - pulsing green dot on LIVE NOW bar
 * 3. addPillHoverEffect()     - smooth scale on category pills
 * 4. formatTime()             - JS mirror of Python fmt() helper
 */

function startRefreshCountdown(intervalSeconds) {
    intervalSeconds = intervalSeconds || 5;
    var bar   = document.getElementById('refresh-bar');
    var label = document.getElementById('refresh-label');
    if (!bar || !label) return;
    var remaining = intervalSeconds;
    function tick() {
        bar.style.width = ((remaining / intervalSeconds) * 100) + '%';
        label.textContent = 'Refreshing in ' + remaining + 's';
        remaining = (remaining <= 0) ? intervalSeconds : remaining - 1;
    }
    tick();
    setInterval(tick, 1000);
}

function animateLiveDot() {
    document.querySelectorAll('.live-label').forEach(function(el) {
        if (!el.querySelector('.live-dot')) {
            var dot = document.createElement('span');
            dot.className = 'live-dot';
            el.prepend(dot);
        }
    });
}

function addPillHoverEffect() {
    document.querySelectorAll('.pill-study,.pill-social,.pill-other').forEach(function(pill) {
        pill.style.transition = 'transform 0.18s ease';
        pill.addEventListener('mouseenter', function() { pill.style.transform = 'scale(1.09)'; });
        pill.addEventListener('mouseleave', function() { pill.style.transform = 'scale(1)'; });
    });
}

function formatTime(totalSeconds) {
    var mins = Math.floor(totalSeconds / 60);
    return mins >= 60 ? Math.floor(mins/60)+'h '+(mins%60)+'m' : mins+'m';
}

document.addEventListener('DOMContentLoaded', function() {
    startRefreshCountdown(5);
    animateLiveDot();
    addPillHoverEffect();
});