(() => {
    'use strict';

    const root = document.getElementById('techText');
    if (!root) return;

    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const textNodes = [];
    while (walker.nextNode()) textNodes.push(walker.currentNode);

    const letters = [];
    textNodes.forEach((textNode) => {
        const fragment = document.createDocumentFragment();
        Array.from(textNode.nodeValue).forEach((character) => {
            if (/\s/.test(character)) {
                fragment.append(document.createTextNode(character));
                return;
            }

            const letter = document.createElement('span');
            letter.className = 'tech-letter';
            letter.dataset.letter = character;
            letter.textContent = character;
            fragment.append(letter);
            letters.push(letter);
        });
        textNode.replaceWith(fragment);
    });

    if (!letters.length) return;

    const motionPreference = window.matchMedia('(prefers-reduced-motion: reduce)');
    let activeLetter = null;
    let sweepIndex = 0;
    let sweepPausedUntil = 0;
    let sweepTimer = 0;

    function setActiveLetter(letter) {
        if (activeLetter === letter) return;
        if (activeLetter) activeLetter.classList.remove('is-active');
        activeLetter = letter;
        if (activeLetter) activeLetter.classList.add('is-active');
    }

    function startSweep() {
        if (sweepTimer || motionPreference.matches) return;
        sweepTimer = window.setInterval(() => {
            if (document.hidden || Date.now() < sweepPausedUntil) return;
            setActiveLetter(letters[sweepIndex]);
            sweepIndex = (sweepIndex + 1) % letters.length;
        }, 220);
    }

    function stopSweep() {
        window.clearInterval(sweepTimer);
        sweepTimer = 0;
        setActiveLetter(null);
        letters.forEach((letter) => letter.classList.remove('is-kicked'));
    }

    function getLetter(target) {
        if (!(target instanceof Element)) return null;
        const letter = target.closest('.tech-letter');
        return letter && root.contains(letter) ? letter : null;
    }

    root.addEventListener('pointermove', (event) => {
        if (motionPreference.matches) return;
        const letter = getLetter(event.target);
        if (!letter) return;
        sweepPausedUntil = Date.now() + 900;
        setActiveLetter(letter);
    });

    root.addEventListener('pointerleave', () => {
        sweepPausedUntil = 0;
        setActiveLetter(null);
    });

    root.addEventListener('click', (event) => {
        if (motionPreference.matches) return;
        const letter = getLetter(event.target);
        if (!letter) return;

        setActiveLetter(letter);
        letter.classList.remove('is-kicked');
        void letter.offsetWidth;
        letter.classList.add('is-kicked');
    });

    motionPreference.addEventListener('change', (event) => {
        if (event.matches) stopSweep();
        else startSweep();
    });

    startSweep();
})();