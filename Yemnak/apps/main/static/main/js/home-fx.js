(function () {
    var reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    var bar = document.createElement('div');
    bar.className = 'scroll-progress';
    document.body.appendChild(bar);

    function updateBar() {
        var max = document.documentElement.scrollHeight - window.innerHeight;
        var ratio = max > 0 ? window.scrollY / max : 0;
        bar.style.transform = 'scaleX(' + ratio + ')';
    }

    window.addEventListener('scroll', updateBar, { passive: true });
    updateBar();

    var hero = document.querySelector('.home-hero');
    if (hero && !reduceMotion) {
        hero.addEventListener('mousemove', function (event) {
            var rect = hero.getBoundingClientRect();
            hero.style.setProperty('--mx', (event.clientX - rect.left) + 'px');
            hero.style.setProperty('--my', (event.clientY - rect.top) + 'px');
        });
    }

    var typed = document.querySelector('[data-typed]');
    if (typed) {
        var words = JSON.parse(typed.getAttribute('data-typed'));
        if (reduceMotion) {
            typed.textContent = words[0];
            return;
        }
        var wordIndex = 0;
        var charIndex = 0;
        var deleting = false;

        function tick() {
            var word = words[wordIndex];
            if (!deleting) {
                charIndex++;
                typed.textContent = ' ' + word.slice(0, charIndex);
                if (charIndex === word.length) {
                    deleting = true;
                    setTimeout(tick, 1600);
                    return;
                }
                setTimeout(tick, 110);
            } else {
                charIndex--;
                typed.textContent = ' ' + word.slice(0, charIndex);
                if (charIndex === 0) {
                    deleting = false;
                    wordIndex = (wordIndex + 1) % words.length;
                    setTimeout(tick, 350);
                    return;
                }
                setTimeout(tick, 55);
            }
        }

        tick();
    }
})();



(function () {
    if (!window.matchMedia('(hover: hover)').matches) {
        return;
    }
    document.querySelectorAll('.occasion-card, .step-card, .ym-home-service-card').forEach(function (card) {
        card.addEventListener('mousemove', function (event) {
            var rect = card.getBoundingClientRect();
            card.style.setProperty('--gx', (event.clientX - rect.left) + 'px');
            card.style.setProperty('--gy', (event.clientY - rect.top) + 'px');
        });
    });
})();


(function () {
    var items = document.querySelectorAll('[data-count]');
    if (!items.length) {
        return;
    }
    var reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    function run(el) {
        var target = parseFloat(el.getAttribute('data-count'));
        var decimals = parseInt(el.getAttribute('data-decimals') || '0', 10);
        var suffix = el.getAttribute('data-suffix') || '';
        if (reduce) {
            el.textContent = target.toFixed(decimals) + suffix;
            return;
        }
        var start = null;
        function step(ts) {
            if (!start) {
                start = ts;
            }
            var p = Math.min((ts - start) / 1400, 1);
            var eased = 1 - Math.pow(1 - p, 3);
            el.textContent = (target * eased).toFixed(decimals) + suffix;
            if (p < 1) {
                requestAnimationFrame(step);
            }
        }
        requestAnimationFrame(step);
    }

    var observer = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
            if (entry.isIntersecting) {
                run(entry.target);
                observer.unobserve(entry.target);
            }
        });
    }, { threshold: 0.4 });

    items.forEach(function (el) {
        observer.observe(el);
    });
})();

(function () {
    var panel = document.querySelector('.occ-panel');
    var tiles = document.querySelectorAll('.occ-tile');
    if (!panel || !tiles.length) {
        return;
    }

    var details = {
        wedding: {
            text: 'ليلة العمر تستاهل أحلى تفاصيل: قاعة تليق بك، وكوشة، وتصوير يحفظ اللحظة.',
            chips: ['قاعة أفراح', 'كوشة وديكور', 'تصوير', 'ضيافة']
        },
        graduation: {
            text: 'احتفل بإنجازك مع مكان مرتب، وتصوير للذكرى، وضيافة تناسب ضيوفك.',
            chips: ['قاعة أو استراحة', 'تصوير', 'ضيافة', 'هدايا']
        },
        newborn: {
            text: 'فرحة وصول الغالي تستاهل ركن مزيّن، وتوزيعات، وضيافة خفيفة.',
            chips: ['ديكور', 'توزيعات', 'ضيافة', 'تصوير']
        },
        engagement: {
            text: 'بداية حكاية جميلة: مكان أنيق، وورود، وتصوير يوثق أول خطوة.',
            chips: ['قاعة صغيرة', 'ورود وهدايا', 'تصوير', 'ضيافة']
        },
        family: {
            text: 'جمعة الأحباب في استراحة مريحة، مع تموين وجلسات تناسب الجميع.',
            chips: ['استراحة', 'تموين ووجبات', 'جلسات', 'ألعاب']
        },
        other: {
            text: 'أي مناسبة تخطر ببالك، نرتب لك تفاصيلها من أول فكرة لآخر ضيف.',
            chips: ['قاعة', 'ديكور', 'تصوير', 'ضيافة']
        }
    };

    var nameEl = document.getElementById('occ-name');
    var textEl = document.getElementById('occ-text');
    var chipsEl = document.getElementById('occ-chips');
    var goEl = document.getElementById('occ-go');

    function select(tile) {
        var slug = tile.getAttribute('data-occasion');
        var info = details[slug] || { text: tile.getAttribute('data-desc'), chips: [] };

        tiles.forEach(function (item) {
            item.classList.toggle('is-active', item === tile);
        });

        panel.setAttribute('data-occasion', slug);
        panel.style.setProperty('--img', "url('" + tile.getAttribute('data-image') + "')");
        nameEl.textContent = tile.getAttribute('data-name');
        textEl.textContent = info.text;
        goEl.setAttribute('href', tile.getAttribute('href'));

        chipsEl.innerHTML = '';
        info.chips.forEach(function (label) {
            var chip = document.createElement('span');
            chip.textContent = label;
            chipsEl.appendChild(chip);
        });

        panel.classList.remove('is-switching');
        void panel.offsetWidth;
        panel.classList.add('is-switching');
    }

    tiles.forEach(function (tile) {
        tile.addEventListener('click', function (event) {
            event.preventDefault();
            select(tile);
        });
    });

    select(tiles[0]);
})();



(function () {
    var slider = document.getElementById('calc-guests');
    if (!slider) {
        return;
    }

    var guestsValue = document.getElementById('calc-guests-value');
    var totalEl = document.getElementById('calc-total');
    var countEl = document.getElementById('calc-count');
    var items = document.querySelectorAll('.calc-item');
    var reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var shown = 0;
    var frame = null;

    function money(value) {
        return Math.round(value).toLocaleString('en-US');
    }

    function price(item, guests) {
        var base = parseFloat(item.getAttribute('data-base') || '0');
        var per = parseFloat(item.getAttribute('data-per') || '0');
        return Math.round((base + per * guests) / 50) * 50;
    }

    function animateTo(target) {
        if (frame) {
            cancelAnimationFrame(frame);
        }
        if (reduce) {
            shown = target;
            totalEl.textContent = money(target);
            return;
        }
        var from = shown;
        var start = null;
        function step(ts) {
            if (!start) {
                start = ts;
            }
            var p = Math.min((ts - start) / 500, 1);
            var eased = 1 - Math.pow(1 - p, 3);
            shown = from + (target - from) * eased;
            totalEl.textContent = money(shown);
            if (p < 1) {
                frame = requestAnimationFrame(step);
            }
        }
        frame = requestAnimationFrame(step);
    }

    function countText(n) {
        if (n === 0) {
            return 'ما اخترت خدمات للحين';
        }
        if (n === 1) {
            return 'خدمة واحدة مختارة';
        }
        if (n === 2) {
            return 'خدمتان مختارتان';
        }
        return n + ' خدمات مختارة';
    }

    function update() {
        var guests = parseInt(slider.value, 10);
        var min = parseInt(slider.min, 10);
        var max = parseInt(slider.max, 10);
        var total = 0;
        var selected = 0;

        guestsValue.textContent = guests;
        slider.style.setProperty('--p', ((guests - min) / (max - min) * 100) + '%');

        items.forEach(function (item) {
            var value = price(item, guests);
            item.querySelector('.calc-price').textContent = money(value) + ' ر.س';
            if (item.classList.contains('is-on')) {
                total += value;
                selected++;
            }
        });

        countEl.textContent = countText(selected);
        animateTo(total);
    }

    items.forEach(function (item) {
        item.addEventListener('click', function () {
            var on = item.classList.toggle('is-on');
            item.setAttribute('aria-pressed', on ? 'true' : 'false');
            update();
        });
    });

    slider.addEventListener('input', update);
    update();
})();
