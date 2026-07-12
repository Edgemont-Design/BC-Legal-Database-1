// Saiyan Showdown - a simple 2-player DBZ-style fighting game (canvas + vanilla JS)

const canvas = document.getElementById('game');
const ctx = canvas.getContext('2d');

const GROUND_Y = 420;
const GRAVITY = 0.7;
const STAGE_LEFT = 20;
const STAGE_RIGHT = canvas.width - 20;

const keys = {};
window.addEventListener('keydown', e => { keys[e.code] = true; });
window.addEventListener('keyup', e => { keys[e.code] = false; });

function rectsOverlap(a, b) {
  return a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y;
}

class Beam {
  constructor(owner, x, y, dir) {
    this.owner = owner;
    this.x = x;
    this.y = y;
    this.dir = dir;
    this.w = 60;
    this.h = 18;
    this.speed = 11;
    this.dead = false;
    this.damage = 22;
  }
  update() {
    this.x += this.speed * this.dir;
    if (this.x < -100 || this.x > canvas.width + 100) this.dead = true;
  }
  hitbox() {
    return { x: this.x - this.w / 2, y: this.y - this.h / 2, w: this.w, h: this.h };
  }
  draw() {
    ctx.save();
    const grad = ctx.createLinearGradient(this.x - this.w / 2, 0, this.x + this.w / 2, 0);
    if (this.owner.color === '#ff9933') {
      grad.addColorStop(0, '#ffffff');
      grad.addColorStop(0.5, '#66e0ff');
      grad.addColorStop(1, '#0077ff');
    } else {
      grad.addColorStop(0, '#ffffff');
      grad.addColorStop(0.5, '#cf66ff');
      grad.addColorStop(1, '#7a00cc');
    }
    ctx.fillStyle = grad;
    ctx.shadowColor = this.owner.color === '#ff9933' ? '#66e0ff' : '#cf66ff';
    ctx.shadowBlur = 20;
    ctx.beginPath();
    ctx.ellipse(this.x, this.y, this.w / 2, this.h / 2, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  }
}

class Fighter {
  constructor(opts) {
    this.name = opts.name;
    this.x = opts.x;
    this.y = GROUND_Y;
    this.w = 44;
    this.h = 90;
    this.facing = opts.facing;
    this.color = opts.color;
    this.auraColor = opts.auraColor;
    this.vx = 0;
    this.vy = 0;
    this.onGround = true;
    this.health = 100;
    this.ki = 0;
    this.state = 'idle'; // idle, walk, jump, crouch, punch, kick, beam, hit, ko
    this.stateTimer = 0;
    this.attackHasHit = false;
    this.controls = opts.controls;
    this.opponent = null;
    this.invulnTimer = 0;
    this.hitStun = 0;
    this.beamCooldown = 0;
  }

  hurtbox() {
    const h = this.state === 'crouch' ? this.h * 0.6 : this.h;
    const y = this.state === 'crouch' ? this.y - h : this.y - this.h;
    return { x: this.x - this.w / 2, y, w: this.w, h };
  }

  attackHitbox() {
    if (this.state !== 'punch' && this.state !== 'kick') return null;
    const reach = this.state === 'punch' ? 34 : 44;
    const y = this.state === 'kick' ? this.y - 40 : this.y - 55;
    const x = this.facing === 1 ? this.x + this.w / 2 : this.x - this.w / 2 - reach;
    return { x, y, w: reach, h: 18 };
  }

  startState(s, duration) {
    this.state = s;
    this.stateTimer = duration;
    this.attackHasHit = false;
  }

  takeDamage(amount, knockback) {
    if (this.invulnTimer > 0 || this.state === 'ko') return;
    this.health = Math.max(0, this.health - amount);
    this.vx = knockback * -this.facing * 1; // pushed away from opponent facing
    this.hitStun = 14;
    this.invulnTimer = 20;
    if (this.health <= 0) {
      this.startState('ko', 9999);
    } else {
      this.startState('hit', 14);
    }
  }

  update(game) {
    const c = this.controls;
    this.facing = this.x < this.opponent.x ? 1 : -1;

    if (this.stateTimer > 0) this.stateTimer--;
    if (this.invulnTimer > 0) this.invulnTimer--;
    if (this.beamCooldown > 0) this.beamCooldown--;

    if (this.hitStun > 0) {
      this.hitStun--;
    } else if (this.state !== 'ko') {
      this.handleInput(c, game);
    }

    // physics
    this.x += this.vx;
    this.vx *= 0.82;
    if (!this.onGround) {
      this.vy += GRAVITY;
      this.y += this.vy;
      if (this.y >= GROUND_Y) {
        this.y = GROUND_Y;
        this.vy = 0;
        this.onGround = true;
        if (this.state === 'jump') this.startState('idle', 0);
      }
    }
    this.x = Math.max(STAGE_LEFT + this.w / 2, Math.min(STAGE_RIGHT - this.w / 2, this.x));

    // regen ki slowly
    this.ki = Math.min(100, this.ki + 0.12);

    // state expiry
    if (this.stateTimer === 0 && (this.state === 'punch' || this.state === 'kick' || this.state === 'hit' || this.state === 'beam')) {
      this.state = this.onGround ? 'idle' : 'jump';
    }
  }

  handleInput(c, game) {
    const pressingLeft = keys[c.left];
    const pressingRight = keys[c.right];
    const busy = this.state === 'punch' || this.state === 'kick' || this.state === 'beam';

    if (!busy) {
      if (keys[c.beam] && this.ki >= 100 && this.beamCooldown === 0 && this.onGround) {
        this.ki = 0;
        this.beamCooldown = 40;
        this.startState('beam', 30);
        game.spawnBeam(this);
      } else if (keys[c.punch] && this.onGround) {
        this.startState('punch', 16);
      } else if (keys[c.kick] && this.onGround) {
        this.startState('kick', 20);
      } else if (keys[c.down] && this.onGround) {
        this.state = 'crouch';
      } else if (keys[c.up] && this.onGround) {
        this.vy = -14;
        this.onGround = false;
        this.startState('jump', 0);
      } else if (pressingLeft && !pressingRight) {
        this.vx = -4.2;
        this.state = this.onGround ? 'walk' : this.state;
      } else if (pressingRight && !pressingLeft) {
        this.vx = 4.2;
        this.state = this.onGround ? 'walk' : this.state;
      } else if (this.onGround) {
        this.state = 'idle';
      }
    } else if (this.onGround && (pressingLeft || pressingRight)) {
      // small drift while attacking
      this.vx += (pressingRight ? 0.6 : pressingLeft ? -0.6 : 0);
    }
  }

  draw() {
    ctx.save();
    const baseX = this.x;
    const baseY = this.y;
    const bodyH = this.state === 'crouch' ? this.h * 0.6 : this.h;
    const bodyY = baseY - bodyH;

    // aura when ki is high
    if (this.ki > 70) {
      ctx.save();
      ctx.globalAlpha = 0.25 + 0.15 * Math.sin(Date.now() / 80);
      ctx.fillStyle = this.auraColor;
      ctx.beginPath();
      ctx.ellipse(baseX, bodyY + bodyH / 2, this.w * 1.1, bodyH * 0.65, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }

    // flash when invulnerable/hit
    if (this.hitStun > 0 && Math.floor(this.hitStun / 3) % 2 === 0) {
      ctx.globalAlpha = 0.5;
    }

    // legs
    ctx.fillStyle = '#222';
    ctx.fillRect(baseX - this.w / 2 + 6, bodyY + bodyH * 0.62, this.w - 12, bodyH * 0.38);

    // torso
    ctx.fillStyle = this.color;
    ctx.fillRect(baseX - this.w / 2, bodyY, this.w, bodyH * 0.62);

    // head
    ctx.fillStyle = '#f2c199';
    ctx.beginPath();
    ctx.arc(baseX, bodyY - 8, 14, 0, Math.PI * 2);
    ctx.fill();

    // hair (spiky)
    ctx.fillStyle = '#111';
    ctx.beginPath();
    ctx.moveTo(baseX - 14, bodyY - 14);
    ctx.lineTo(baseX - 6, bodyY - 34);
    ctx.lineTo(baseX, bodyY - 16);
    ctx.lineTo(baseX + 6, bodyY - 36);
    ctx.lineTo(baseX + 14, bodyY - 14);
    ctx.closePath();
    ctx.fill();

    // arm / attack indicator
    ctx.fillStyle = '#f2c199';
    const armDir = this.facing;
    if (this.state === 'punch') {
      ctx.fillRect(baseX + armDir * this.w / 2, bodyY + bodyH * 0.15, armDir * 34, 10);
    } else if (this.state === 'kick') {
      ctx.fillStyle = '#222';
      ctx.fillRect(baseX + armDir * this.w / 2, bodyY + bodyH * 0.4, armDir * 44, 12);
    } else if (this.state === 'beam') {
      ctx.fillRect(baseX + armDir * this.w / 2, bodyY + bodyH * 0.15, armDir * 20, 10);
    } else {
      ctx.fillRect(baseX - this.w / 2 - 4, bodyY + bodyH * 0.15, 8, bodyH * 0.35);
      ctx.fillRect(baseX + this.w / 2 - 4, bodyY + bodyH * 0.15, 8, bodyH * 0.35);
    }

    if (this.state === 'ko') {
      ctx.globalAlpha = 1;
      ctx.strokeStyle = '#fff';
      ctx.font = '20px sans-serif';
    }

    ctx.restore();

    // name label removed (shown in HUD)
  }
}

class Game {
  constructor() {
    this.p1 = new Fighter({
      name: 'Goku', x: 220, facing: 1, color: '#ff9933', auraColor: '#66e0ff',
      controls: { left: 'KeyA', right: 'KeyD', up: 'KeyW', down: 'KeyS', punch: 'KeyF', kick: 'KeyG', beam: 'KeyH' }
    });
    this.p2 = new Fighter({
      name: 'Vegeta', x: 740, facing: -1, color: '#3355cc', auraColor: '#cf66ff',
      controls: { left: 'ArrowLeft', right: 'ArrowRight', up: 'ArrowUp', down: 'ArrowDown', punch: 'KeyK', kick: 'KeyL', beam: 'Semicolon' }
    });
    this.p1.opponent = this.p2;
    this.p2.opponent = this.p1;
    this.beams = [];
    this.timeLeft = 60;
    this.frameCount = 0;
    this.running = false;
    this.over = false;

    this.overlay = document.getElementById('overlay');
    this.overlayTitle = document.getElementById('overlay-title');
    this.overlaySub = document.getElementById('overlay-sub');
    this.overlayBtn = document.getElementById('overlay-btn');
    this.overlayBtn.addEventListener('click', () => this.start());
  }

  spawnBeam(owner) {
    const x = owner.x + owner.facing * (owner.w / 2 + 10);
    const y = owner.y - owner.h * 0.4;
    this.beams.push(new Beam(owner, x, y, owner.facing));
  }

  start() {
    this.p1.health = 100; this.p1.ki = 0; this.p1.x = 220; this.p1.state = 'idle';
    this.p2.health = 100; this.p2.ki = 0; this.p2.x = 740; this.p2.state = 'idle';
    this.beams = [];
    this.timeLeft = 60;
    this.frameCount = 0;
    this.running = true;
    this.over = false;
    this.overlay.classList.add('hidden');
  }

  endRound(message) {
    this.running = false;
    this.over = true;
    this.overlayTitle.textContent = message;
    this.overlaySub.textContent = 'Press the button to fight again';
    this.overlayBtn.textContent = 'Rematch';
    this.overlay.classList.remove('hidden');
  }

  update() {
    if (!this.running) return;

    this.frameCount++;
    if (this.frameCount % 60 === 0) {
      this.timeLeft--;
      document.getElementById('timer').textContent = this.timeLeft;
    }

    this.p1.update(this);
    this.p2.update(this);

    // prevent overlap by separating fighters
    const minDist = (this.p1.w + this.p2.w) / 2;
    if (Math.abs(this.p1.x - this.p2.x) < minDist) {
      const overlap = minDist - Math.abs(this.p1.x - this.p2.x);
      const push = overlap / 2;
      if (this.p1.x < this.p2.x) {
        this.p1.x -= push; this.p2.x += push;
      } else {
        this.p1.x += push; this.p2.x -= push;
      }
    }

    // melee hit detection
    this.checkMelee(this.p1, this.p2);
    this.checkMelee(this.p2, this.p1);

    // beams
    this.beams.forEach(b => b.update());
    this.beams.forEach(b => {
      const target = b.owner === this.p1 ? this.p2 : this.p1;
      if (!b.dead && rectsOverlap(b.hitbox(), target.hurtbox())) {
        target.takeDamage(b.damage, 8);
        b.dead = true;
      }
    });
    this.beams = this.beams.filter(b => !b.dead);

    // beam clash (optional flair): if two beams overlap, cancel both
    for (let i = 0; i < this.beams.length; i++) {
      for (let j = i + 1; j < this.beams.length; j++) {
        const a = this.beams[i], b = this.beams[j];
        if (a.owner !== b.owner && rectsOverlap(a.hitbox(), b.hitbox())) {
          a.dead = true; b.dead = true;
        }
      }
    }
    this.beams = this.beams.filter(b => !b.dead);

    document.getElementById('p1-health').style.width = this.p1.health + '%';
    document.getElementById('p2-health').style.width = this.p2.health + '%';
    document.getElementById('p1-ki').style.width = this.p1.ki + '%';
    document.getElementById('p2-ki').style.width = this.p2.ki + '%';

    if (this.p1.state === 'ko' || this.p2.state === 'ko') {
      const winner = this.p1.state === 'ko' ? this.p2.name : this.p1.name;
      this.endRound(winner + ' Wins!');
    } else if (this.timeLeft <= 0) {
      let msg;
      if (this.p1.health > this.p2.health) msg = this.p1.name + ' Wins!';
      else if (this.p2.health > this.p1.health) msg = this.p2.name + ' Wins!';
      else msg = 'Draw!';
      this.endRound(msg);
    }
  }

  checkMelee(attacker, defender) {
    const hb = attacker.attackHitbox();
    if (!hb || attacker.attackHasHit) return;
    if (rectsOverlap(hb, defender.hurtbox())) {
      attacker.attackHasHit = true;
      const dmg = attacker.state === 'punch' ? 6 : 10;
      defender.takeDamage(dmg, attacker.state === 'punch' ? 5 : 8);
      attacker.ki = Math.min(100, attacker.ki + 6);
    }
  }

  drawBackground() {
    // simple mountains silhouette
    ctx.fillStyle = 'rgba(20,15,10,0.5)';
    ctx.beginPath();
    ctx.moveTo(0, GROUND_Y);
    ctx.lineTo(120, GROUND_Y - 90);
    ctx.lineTo(260, GROUND_Y);
    ctx.lineTo(400, GROUND_Y - 130);
    ctx.lineTo(560, GROUND_Y);
    ctx.lineTo(700, GROUND_Y - 80);
    ctx.lineTo(860, GROUND_Y);
    ctx.lineTo(960, GROUND_Y - 60);
    ctx.lineTo(960, GROUND_Y);
    ctx.closePath();
    ctx.fill();

    // ground line
    ctx.strokeStyle = 'rgba(255,255,255,0.15)';
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(0, GROUND_Y);
    ctx.lineTo(canvas.width, GROUND_Y);
    ctx.stroke();
  }

  draw() {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    this.drawBackground();
    this.p1.draw();
    this.p2.draw();
    this.beams.forEach(b => b.draw());
  }

  loop() {
    this.update();
    this.draw();
    requestAnimationFrame(() => this.loop());
  }
}

const game = new Game();
game.overlayTitle.textContent = 'Saiyan Showdown';
game.overlaySub.textContent = 'A DBZ-style 2-player brawler';
game.overlayBtn.textContent = 'Start';
game.loop();
