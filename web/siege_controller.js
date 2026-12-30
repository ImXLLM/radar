/**
 * KAIROS-DEZHBAN // BATTLEFIELD SIEGE & MARKET SPAWNER (web/siege_controller.js)
 * Adapted from ImXLLM/mairon (modules/enemies.js & modules/combat.js).
 * 
 * Maps live /api/v1/hud/state telemetry into living battlefield entities:
 * - Whale Titans: Armored Battering Rams (Longs) & Catapult Engines (Shorts).
 * - Trapped-Whale FADE Squeeze: Fiery magical chains lock trapped whales,
 *   citadel ballistas obliterate them, and physical gold coin particles arc into the vault.
 * - Oracle Caravans: Rapid stealth supply wagons ambushed by rogue scouts.
 */

import * as THREE from './three.min.js';

export class SiegeController {
  constructor(worldEngine, onEntityTapCallback) {
    this.engine = worldEngine;
    this.scene = worldEngine.scene;
    this.onEntityTap = onEntityTapCallback;

    this.enemies = []; // Active siege units
    this.projectiles = []; // Ballista bolts
    this.goldCoins = []; // Flying reward coins
    this.caravans = []; // Oracle supply wagons

    this.raycaster = new THREE.Raycaster();
    this.mouse = new THREE.Vector2();

    this._setupMaterials();
    this._setupInteraction();
  }

  _setupMaterials() {
    this.matLongWhale = new THREE.MeshStandardMaterial({
      color: 0x00ffa3,
      emissive: 0x004422,
      roughness: 0.5,
      metalness: 0.5,
      flatShading: true,
    });
    this.matShortWhale = new THREE.MeshStandardMaterial({
      color: 0xff3b30,
      emissive: 0x441111,
      roughness: 0.5,
      metalness: 0.5,
      flatShading: true,
    });
    this.matTrapped = new THREE.MeshStandardMaterial({
      color: 0xffb800,
      emissive: 0x663300,
      roughness: 0.4,
      metalness: 0.6,
      flatShading: true,
    });
    this.matGold = new THREE.MeshStandardMaterial({
      color: 0xffd700,
      emissive: 0x886600,
      roughness: 0.2,
      metalness: 0.9,
    });
    this.matBolt = new THREE.MeshBasicMaterial({ color: 0x00ffa3 });
  }

  _setupInteraction() {
    this.engine.canvas.addEventListener('pointerdown', (e) => {
      const rect = this.engine.canvas.getBoundingClientRect();
      this.mouse.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      this.mouse.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;

      this.raycaster.setFromCamera(this.mouse, this.engine.camera);
      const meshes = this.enemies.map((e) => e.mesh);
      const intersects = this.raycaster.intersectObjects(meshes, true);

      if (intersects.length > 0) {
        let hitObj = intersects[0].object;
        while (hitObj.parent && !hitObj.userData.entityData) {
          hitObj = hitObj.parent;
        }
        if (hitObj.userData.entityData) {
          this.onEntityTap(hitObj.userData.entityData);
        }
      }
    });
  }

  syncMarketTelemetry(state) {
    // Process Whale Prints into 3D Siege Units
    const prints = state.recent_whale_prints || [];
    prints.forEach((print) => {
      if (!this.enemies.find((e) => e.id === print.symbol)) {
        this.spawnWhaleTitan(print);
      }
    });

    // Process Oracle Dislocation Caravans
    const dislocations = state.oracle_dislocations || [];
    dislocations.forEach((disc) => {
      if (this.caravans.length < 2) {
        this.spawnOracleCaravan(disc);
      }
    });
  }

  spawnWhaleTitan(print) {
    const isLong = print.side === 'LONG';
    const isTrapped = (print.buffer || 10.0) <= 2.0;

    const group = new THREE.Group();
    const scale = Math.max(0.9, Math.min(2.5, 1.0 + Math.log10(print.size_usd / 50000) * 0.4));
    group.scale.set(scale, scale, scale);

    const mat = isTrapped ? this.matTrapped : (isLong ? this.matLongWhale : this.matShortWhale);

    // Torso / Engine Body
    const bodyGeo = new THREE.BoxGeometry(2, 2.5, 3);
    const body = new THREE.Mesh(bodyGeo, mat);
    body.position.y = 1.5;
    body.castShadow = true;
    group.add(body);

    // Battering Ram / Horns
    const ramGeo = new THREE.ConeGeometry(0.8, 2.2, 5);
    const ram = new THREE.Mesh(ramGeo, mat);
    ram.rotation.x = Math.PI / 2;
    ram.position.set(0, 1.5, -2.2);
    group.add(ram);

    // Initial position: Marching toward the Citadel from distance
    const angle = Math.random() * Math.PI * 2;
    const dist = 32 + Math.random() * 8;
    group.position.set(Math.cos(angle) * dist, -5, Math.sin(angle) * dist);
    group.lookAt(0, 0, 0);

    group.userData.entityData = print;
    this.scene.add(group);

    const entity = {
      id: print.symbol,
      mesh: group,
      speed: isTrapped ? 0.02 : 0.05,
      isTrapped,
      hp: isTrapped ? 1 : 10,
    };
    this.enemies.push(entity);

    // If trapped, automatically trigger ballista annihilation barrage
    if (isTrapped) {
      setTimeout(() => this.fireBallistaBarrage(entity), 800);
    }
  }

  fireBallistaBarrage(targetEntity) {
    const startPos = new THREE.Vector3(0, 8, 0); // Fortress keep top
    const targetPos = targetEntity.mesh.position.clone();

    // Create molten bolt
    const boltGeo = new THREE.CylinderGeometry(0.2, 0.2, 1.5, 6);
    boltGeo.rotateX(Math.PI / 2);
    const bolt = new THREE.Mesh(boltGeo, this.matBolt);
    bolt.position.copy(startPos);
    bolt.lookAt(targetPos);
    this.scene.add(bolt);

    this.projectiles.push({
      mesh: bolt,
      target: targetEntity,
      start: startPos,
      end: targetPos,
      progress: 0.0,
    });
  }

  spawnGoldCoinFountain(pos) {
    this.engine.triggerScreenShake(1.2);
    const count = 18;
    for (let i = 0; i < count; i++) {
      const coinGeo = new THREE.CylinderGeometry(0.4, 0.4, 0.15, 8);
      const coin = new THREE.Mesh(coinGeo, this.matGold);
      coin.position.copy(pos);
      coin.position.y += 1.5;

      const vel = new THREE.Vector3(
        (Math.random() - 0.5) * 0.8,
        0.8 + Math.random() * 0.6,
        (Math.random() - 0.5) * 0.8
      );

      this.scene.add(coin);
      this.goldCoins.push({ mesh: coin, vel, target: new THREE.Vector3(0, 7, 0) });
    }
  }

  spawnOracleCaravan(disc) {
    const wagonGeo = new THREE.BoxGeometry(1.4, 1.2, 2.2);
    const wagon = new THREE.Mesh(wagonGeo, this.matGold);
    wagon.position.set(-35, -5.5, (Math.random() - 0.5) * 20);
    this.scene.add(wagon);
    this.caravans.push({ mesh: wagon, speed: 0.22, info: disc });
  }

  update(dt) {
    // 1. Update Marching Siege Enemies
    for (let i = this.enemies.length - 1; i >= 0; i--) {
      const e = this.enemies[i];
      const dir = new THREE.Vector3(0, -5, 0).sub(e.mesh.position).normalize();
      e.mesh.position.addScaledVector(dir, e.speed);

      // Trapped energy chain pulsation
      if (e.isTrapped) {
        e.mesh.rotation.y += 0.05;
      }
    }

    // 2. Update Ballista Bolts
    for (let i = this.projectiles.length - 1; i >= 0; i--) {
      const p = this.projectiles[i];
      p.progress += 0.08;
      p.mesh.position.lerpVectors(p.start, p.end, p.progress);

      if (p.progress >= 1.0) {
        // Hit! Obliterate target and spawn gold fountain
        this.scene.remove(p.mesh);
        this.projectiles.splice(i, 1);

        const enemyIdx = this.enemies.indexOf(p.target);
        if (enemyIdx >= 0) {
          const enemy = this.enemies[enemyIdx];
          this.spawnGoldCoinFountain(enemy.mesh.position);
          this.scene.remove(enemy.mesh);
          this.enemies.splice(enemyIdx, 1);
        }
      }
    }

    // 3. Update Flying Gold Coins
    for (let i = this.goldCoins.length - 1; i >= 0; i--) {
      const c = this.goldCoins[i];
      c.mesh.position.add(c.vel);
      c.vel.y -= 0.03; // gravity

      // Arc toward Citadel Vault
      const toVault = c.target.clone().sub(c.mesh.position).normalize();
      c.mesh.position.addScaledVector(toVault, 0.4);
      c.mesh.rotation.x += 0.2;
      c.mesh.rotation.y += 0.2;

      if (c.mesh.position.distanceTo(c.target) < 1.5) {
        this.scene.remove(c.mesh);
        this.goldCoins.splice(i, 1);
      }
    }

    // 4. Update Oracle Caravans
    for (let i = this.caravans.length - 1; i >= 0; i--) {
      const w = this.caravans[i];
      w.mesh.position.x += w.speed;
      if (w.mesh.position.x > 35) {
        this.scene.remove(w.mesh);
        this.caravans.splice(i, 1);
      }
    }
  }
}
