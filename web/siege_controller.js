/**
 * KAIROS-DEZHBAN // BATTLEFIELD SIEGE & MARKET SPAWNER (web/siege_controller.js)
 * Overhauled in v2.1.0-CITADEL-OVERHAUL.
 * 
 * Maps live market events into stylized 3D siege warfare:
 * - Armored Battering Rams (Longs) & Catapult Engines (Shorts).
 * - Trapped-Whale FADE Squeeze: Fiery golden plasma chains tether the unit,
 *   a lightning turret beam obliterates it, and coins fountain into the keep.
 * - Tap-to-target defense: Tapping fires high-intensity laser bolts from towers with impact sparks.
 */

const THREE = window.THREE;

export class SiegeController {
  constructor(worldEngine, onEntityTapCallback) {
    this.engine = worldEngine;
    this.scene = worldEngine.scene;
    this.onEntityTap = onEntityTapCallback;

    this.enemies = [];
    this.projectiles = [];
    this.goldCoins = [];
    this.caravans = [];
    this.impactSparks = [];

    this.raycaster = new THREE.Raycaster();
    this.mouse = new THREE.Vector2();

    this._setupMaterials();
    this._setupInteraction();
  }

  _setupMaterials() {
    this.matLongRam = new THREE.MeshStandardMaterial({
      color: 0x00ffa3,
      emissive: 0x003318,
      roughness: 0.4,
      metalness: 0.7,
      flatShading: true,
    });
    this.matShortCatapult = new THREE.MeshStandardMaterial({
      color: 0xff3b30,
      emissive: 0x380a0a,
      roughness: 0.4,
      metalness: 0.7,
      flatShading: true,
    });
    this.matTrappedChain = new THREE.MeshStandardMaterial({
      color: 0xffb800,
      emissive: 0x884400,
      roughness: 0.3,
      metalness: 0.8,
      wireframe: true,
    });
    this.matGoldCoin = new THREE.MeshStandardMaterial({
      color: 0xffd700,
      emissive: 0xaa7700,
      roughness: 0.15,
      metalness: 0.95,
    });
    this.matLaserBolt = new THREE.MeshBasicMaterial({ color: 0x00ffff });
  }

  _setupInteraction() {
    this.engine.canvas.addEventListener('pointerup', (e) => {
      // Only fire if not dragging camera
      if (this.engine.isPointerDown) return;

      const rect = this.engine.canvas.getBoundingClientRect();
      this.mouse.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      this.mouse.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;

      this.raycaster.setFromCamera(this.mouse, this.engine.camera);

      // 1. Check if an enemy titan was tapped
      const meshes = this.enemies.map((e) => e.mesh);
      const intersects = this.raycaster.intersectObjects(meshes, true);

      if (intersects.length > 0) {
        let hitObj = intersects[0].object;
        while (hitObj.parent && !hitObj.userData.entityData) {
          hitObj = hitObj.parent;
        }
        if (hitObj.userData.entityData) {
          this.fireDefenseLaser(intersects[0].point);
          this.onEntityTap(hitObj.userData.entityData);
          return;
        }
      }

      // 2. Otherwise fire defensive plasma bolt to terrain tap location
      const groundIntersects = this.raycaster.intersectObjects(this.scene.children, true);
      if (groundIntersects.length > 0) {
        this.fireDefenseLaser(groundIntersects[0].point);
      }
    });
  }

  fireDefenseLaser(targetPos) {
    const towerY = 12.0;
    const startPos = new THREE.Vector3(0, towerY, 0);

    const boltGeo = new THREE.CylinderGeometry(0.18, 0.18, 2.4, 6);
    boltGeo.rotateX(Math.PI / 2);
    const bolt = new THREE.Mesh(boltGeo, this.matLaserBolt);
    bolt.position.copy(startPos);
    bolt.lookAt(targetPos);
    this.scene.add(bolt);

    this.projectiles.push({
      mesh: bolt,
      start: startPos,
      end: targetPos.clone(),
      progress: 0.0,
      speed: 0.12,
    });
  }

  syncMarketTelemetry(state) {
    // Process Whale Prints into 3D Siege Units
    const prints = state.recent_whale_prints || [];
    prints.forEach((print) => {
      if (!this.enemies.find((e) => e.id === print.symbol)) {
        this.spawnSiegeUnit(print);
      }
    });

    // Process Oracle Dislocation Caravans
    const dislocations = state.oracle_dislocations || [];
    dislocations.forEach((disc) => {
      if (this.caravans.length < 2) {
        this.spawnOracleCaravan(disc);
      }
    });

    // Pulse Crystal Core if trapped whale is active
    const hasTrapped = prints.some((p) => (p.buffer || 10.0) <= 2.0);
    this.engine.setCrystalState(hasTrapped ? 'fade_squeeze' : 'normal');
  }

  spawnSiegeUnit(print) {
    const isLong = print.side === 'LONG';
    const isTrapped = (print.buffer || 10.0) <= 2.0;

    const group = new THREE.Group();
    const scale = Math.max(1.0, Math.min(2.8, 1.2 + Math.log10(print.size_usd / 50000) * 0.45));
    group.scale.set(scale, scale, scale);

    const mat = isLong ? this.matLongRam : this.matShortCatapult;

    // Chassis / Frame
    const frameGeo = new THREE.BoxGeometry(2.4, 1.2, 3.8);
    const frame = new THREE.Mesh(frameGeo, mat);
    frame.position.y = 0.8;
    frame.castShadow = true;
    group.add(frame);

    // Battering Ram / Projectile Arm
    const armGeo = new THREE.ConeGeometry(0.9, 2.8, 6);
    const arm = new THREE.Mesh(armGeo, mat);
    arm.rotation.x = Math.PI / 2;
    arm.position.set(0, 1.6, -2.4);
    group.add(arm);

    // Trapped Squeeze Fiery Ring Enclosure
    if (isTrapped) {
      const cageGeo = new THREE.TorusGeometry(2.8, 0.12, 8, 16);
      cageGeo.rotateX(Math.PI / 2);
      const cage = new THREE.Mesh(cageGeo, this.matTrappedChain);
      cage.position.y = 1.2;
      group.add(cage);
    }

    // Spawn approaching from tactical perimeter
    const angle = Math.random() * Math.PI * 2;
    const dist = 38 + Math.random() * 8;
    group.position.set(Math.cos(angle) * dist, -4.5, Math.sin(angle) * dist);
    group.lookAt(0, -4.5, 0);

    group.userData.entityData = print;
    this.scene.add(group);

    const entity = {
      id: print.symbol,
      mesh: group,
      speed: isTrapped ? 0.015 : 0.045,
      isTrapped,
    };
    this.enemies.push(entity);

    // If trapped, automatically unleash ballista barrage
    if (isTrapped) {
      setTimeout(() => this.fireDefenseLaser(group.position), 600);
    }
  }

  spawnOracleCaravan(disc) {
    const wagonGeo = new THREE.BoxGeometry(1.6, 1.4, 2.6);
    const wagon = new THREE.Mesh(wagonGeo, this.matGoldCoin);
    wagon.position.set(-42, -4.2, (Math.random() - 0.5) * 25);
    this.scene.add(wagon);
    this.caravans.push({ mesh: wagon, speed: 0.24, info: disc });
  }

  spawnCoinFountain(pos) {
    this.engine.triggerScreenShake(1.2);
    const count = 22;
    for (let i = 0; i < count; i++) {
      const coinGeo = new THREE.CylinderGeometry(0.45, 0.45, 0.16, 8);
      const coin = new THREE.Mesh(coinGeo, this.matGoldCoin);
      coin.position.copy(pos);
      coin.position.y += 1.5;

      const vel = new THREE.Vector3(
        (Math.random() - 0.5) * 0.9,
        0.9 + Math.random() * 0.7,
        (Math.random() - 0.5) * 0.9
      );

      this.scene.add(coin);
      this.goldCoins.push({ mesh: coin, vel, target: new THREE.Vector3(0, 16.5, 0) });
    }
  }

  update(dt) {
    // 1. Advance Marching Siege Units
    for (let i = this.enemies.length - 1; i >= 0; i--) {
      const e = this.enemies[i];
      const dir = new THREE.Vector3(0, -4.5, 0).sub(e.mesh.position).normalize();
      e.mesh.position.addScaledVector(dir, e.speed);

      if (e.isTrapped) {
        e.mesh.rotation.y += 0.04;
      }
    }

    // 2. Animate Laser Defense Bolts
    for (let i = this.projectiles.length - 1; i >= 0; i--) {
      const p = this.projectiles[i];
      p.progress += p.speed;
      p.mesh.position.lerpVectors(p.start, p.end, p.progress);

      if (p.progress >= 1.0) {
        this.scene.remove(p.mesh);
        this.projectiles.splice(i, 1);

        // Check if hit enemy
        for (let j = this.enemies.length - 1; j >= 0; j--) {
          const e = this.enemies[j];
          if (e.mesh.position.distanceTo(p.end) < 4.0) {
            this.spawnCoinFountain(e.mesh.position);
            this.scene.remove(e.mesh);
            this.enemies.splice(j, 1);
            break;
          }
        }
      }
    }

    // 3. Animate Flying Gold Coins Arcing into Vault Keep
    for (let i = this.goldCoins.length - 1; i >= 0; i--) {
      const c = this.goldCoins[i];
      c.mesh.position.add(c.vel);
      c.vel.y -= 0.035; // gravity

      const toVault = c.target.clone().sub(c.mesh.position).normalize();
      c.mesh.position.addScaledVector(toVault, 0.45);
      c.mesh.rotation.x += 0.25;
      c.mesh.rotation.y += 0.25;

      if (c.mesh.position.distanceTo(c.target) < 2.0) {
        this.scene.remove(c.mesh);
        this.goldCoins.splice(i, 1);
      }
    }

    // 4. Animate Oracle Caravans
    for (let i = this.caravans.length - 1; i >= 0; i--) {
      const w = this.caravans[i];
      w.mesh.position.x += w.speed;
      if (w.mesh.position.x > 42) {
        this.scene.remove(w.mesh);
        this.caravans.splice(i, 1);
      }
    }
  }
}
