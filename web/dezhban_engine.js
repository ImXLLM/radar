/**
 * KAIROS-DEZHBAN // PROCEDURAL 3D CITADEL WORLD ENGINE (web/dezhban_engine.js)
 * Overhauled in v2.1.0-CITADEL-OVERHAUL.
 * 
 * Generates an epic, stylized dark-cyber-fantasy tactical fortress:
 * - Multi-tiered stepped central keep with stone battlements and realistic crenellations.
 * - 4 octagonal corner towers with overhanging machicolations and rotating runic rings.
 * - Floating Sovereign Vault Crystal Core (Octahedron/Icosahedron) pulsing emissive light.
 * - Low-poly vertex-displaced tactical terrain with glowing energy moat and drawbridge.
 * - Dynamic lighting: Key moonlight, teal rim backlights, and 4 flickering amber PointLights.
 * - Atmospheric rising embers and celestial starfield.
 * - Touch swipe / pan orbital camera rotation with gentle idle drift.
 */

const THREE = window.THREE;

export class DezhbanWorldEngine {
  constructor(canvas) {
    this.canvas = canvas;
    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0x0a111e);
    this.scene.fog = new THREE.FogExp2(0x0a111e, 0.022);

    // Orbital camera controls state
    this.orbitRadius = 42;
    this.orbitTheta = 0.0; // Horizontal angle
    this.orbitPhi = 0.55;  // Vertical pitch (radians)
    this.isPointerDown = false;
    this.lastPointerX = 0;
    this.lastPointerY = 0;
    this.idleDrift = true;

    // Camera setup
    const aspect = canvas.clientWidth / canvas.clientHeight || 1.0;
    this.camera = new THREE.PerspectiveCamera(48, aspect, 0.5, 350);
    this._updateCameraPosition();

    // WebGL Renderer
    this.renderer = new THREE.WebGLRenderer({
      canvas: this.canvas,
      antialias: true,
      powerPreference: 'high-performance',
    });
    this.renderer.setSize(canvas.clientWidth, canvas.clientHeight, false);
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;

    this.braziers = [];
    this.runicRings = [];
    this.embers = null;
    this.vaultCrystal = null;
    this.shakeIntensity = 0.0;

    this._setupMaterials();
    this._buildAtmosphere();
    this._buildTerrain();
    this._buildCitadel();
    this._buildVaultCrystalCore();
    this._buildRisingEmbers();
    this._setupOrbitalTouchControls();

    window.addEventListener('resize', () => this.resize());
  }

  _updateCameraPosition() {
    this.camera.position.x = this.orbitRadius * Math.sin(this.orbitPhi) * Math.sin(this.orbitTheta);
    this.camera.position.y = this.orbitRadius * Math.cos(this.orbitPhi);
    this.camera.position.z = this.orbitRadius * Math.sin(this.orbitPhi) * Math.cos(this.orbitTheta);
    this.camera.lookAt(0, 5.5, 0);
  }

  resize() {
    const w = this.canvas.clientWidth;
    const h = this.canvas.clientHeight;
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(w, h, false);
  }

  _setupMaterials() {
    this.matStoneDark = new THREE.MeshStandardMaterial({
      color: 0x18202e,
      roughness: 0.85,
      metalness: 0.15,
      flatShading: true,
    });
    this.matStoneTrim = new THREE.MeshStandardMaterial({
      color: 0x243147,
      roughness: 0.75,
      metalness: 0.25,
      flatShading: true,
    });
    this.matObsidianTerrain = new THREE.MeshStandardMaterial({
      color: 0x0f1624,
      roughness: 0.9,
      metalness: 0.1,
      flatShading: true,
    });
    this.matMoatEnergy = new THREE.MeshStandardMaterial({
      color: 0x00e1ff,
      emissive: 0x005577,
      roughness: 0.2,
      metalness: 0.8,
      transparent: true,
      opacity: 0.88,
    });
    this.matRunicGlow = new THREE.MeshBasicMaterial({
      color: 0x00ffa3,
      wireframe: true,
      transparent: true,
      opacity: 0.75,
    });
    this.matCrystalCore = new THREE.MeshStandardMaterial({
      color: 0x00ffa3,
      emissive: 0x00ffa3,
      emissiveIntensity: 0.85,
      roughness: 0.1,
      metalness: 0.9,
      flatShading: true,
    });
  }

  _buildAtmosphere() {
    // Ambient teal backfill
    const ambient = new THREE.AmbientLight(0x162638, 1.4);
    this.scene.add(ambient);

    // Cool key moonlight casting sharp tactical shadows
    const moon = new THREE.DirectionalLight(0x80b5ff, 1.8);
    moon.position.set(30, 50, -25);
    moon.castShadow = true;
    moon.shadow.mapSize.width = 1024;
    moon.shadow.mapSize.height = 1024;
    moon.shadow.camera.near = 10;
    moon.shadow.camera.far = 120;
    moon.shadow.camera.left = -25;
    moon.shadow.camera.right = 25;
    moon.shadow.camera.top = 25;
    moon.shadow.camera.bottom = -25;
    this.scene.add(moon);

    // Cyan rim backlight for high-contrast edges
    const rimLight = new THREE.DirectionalLight(0x00ffa3, 1.1);
    rimLight.position.set(-30, 20, 30);
    this.scene.add(rimLight);

    // Distant starfield
    const starCount = 450;
    const starGeo = new THREE.BufferGeometry();
    const starPositions = new Float32Array(starCount * 3);
    for (let i = 0; i < starCount * 3; i += 3) {
      starPositions[i] = (Math.random() - 0.5) * 220;
      starPositions[i + 1] = 25 + Math.random() * 90;
      starPositions[i + 2] = (Math.random() - 0.5) * 220;
    }
    starGeo.setAttribute('position', new THREE.BufferAttribute(starPositions, 3));
    const starMat = new THREE.PointsMaterial({ color: 0x88ccff, size: 0.7, transparent: true, opacity: 0.75 });
    this.scene.add(new THREE.Points(starGeo, starMat));
  }

  _buildTerrain() {
    // 1. Faceted low-poly valley floor with noise displacement
    const valleyGeo = new THREE.PlaneGeometry(240, 240, 28, 28);
    valleyGeo.rotateX(-Math.PI / 2);
    const pos = valleyGeo.attributes.position;
    for (let i = 0; i < pos.count; i++) {
      const vx = pos.getX(i);
      const vz = pos.getZ(i);
      const distFromCenter = Math.sqrt(vx * vx + vz * vz);
      if (distFromCenter > 22) {
        // Displace outer terrain with jagged low-poly ridges
        const ridge = Math.sin(vx * 0.08) * Math.cos(vz * 0.08) * 3.5;
        pos.setY(i, ridge - 4.5);
      } else {
        pos.setY(i, -4.5);
      }
    }
    valleyGeo.computeVertexNormals();
    const valley = new THREE.Mesh(valleyGeo, this.matObsidianTerrain);
    valley.receiveShadow = true;
    this.scene.add(valley);

    // 2. Fortified Crag Plateau
    const cragGeo = new THREE.CylinderGeometry(20, 26, 5, 12);
    const crag = new THREE.Mesh(cragGeo, this.matStoneDark);
    crag.position.set(0, -2.0, 0);
    crag.receiveShadow = true;
    this.scene.add(crag);

    // 3. Ethereal Cyan Energy Moat
    const moatGeo = new THREE.RingGeometry(20.5, 23.5, 24);
    moatGeo.rotateX(-Math.PI / 2);
    const moat = new THREE.Mesh(moatGeo, this.matMoatEnergy);
    moat.position.set(0, -1.95, 0);
    this.scene.add(moat);

    // 4. Fortified Stone Drawbridge connecting gate to valley
    const bridgeGeo = new THREE.BoxGeometry(4.5, 0.6, 9);
    const bridge = new THREE.Mesh(bridgeGeo, this.matStoneTrim);
    bridge.position.set(0, -1.8, 12);
    bridge.receiveShadow = true;
    this.scene.add(bridge);
  }

  _buildCitadel() {
    this.citadelGroup = new THREE.Group();

    // 1. Lower Stepped Bastion
    const bastionGeo = new THREE.BoxGeometry(16, 5, 16);
    const bastion = new THREE.Mesh(bastionGeo, this.matStoneDark);
    bastion.position.set(0, 2.5, 0);
    bastion.castShadow = true;
    bastion.receiveShadow = true;
    this.citadelGroup.add(bastion);

    // 2. Upper Central Keep
    const keepGeo = new THREE.BoxGeometry(10, 8, 10);
    const keep = new THREE.Mesh(keepGeo, this.matStoneTrim);
    keep.position.set(0, 8.5, 0);
    keep.castShadow = true;
    keep.receiveShadow = true;
    this.citadelGroup.add(keep);

    // 3. Keep Parapet & Crenellations (Merlons along top edges)
    this._buildCrenellations(keep.position.x, 12.8, keep.position.z, 10, 10);

    // 4. Fortified Arch Gateway with Glowing Portcullis
    const gateGeo = new THREE.BoxGeometry(4, 4.5, 1.2);
    const gate = new THREE.Mesh(gateGeo, this.matMoatEnergy);
    gate.position.set(0, 2.2, 8.1);
    this.citadelGroup.add(gate);

    // 5. 4 Octagonal Corner Defense Watchtowers
    const towerOffsets = [
      [-8, -8],
      [8, -8],
      [-8, 8],
      [8, 8],
    ];
    towerOffsets.forEach(([tx, tz]) => {
      // Octagonal tower body
      const towerGeo = new THREE.CylinderGeometry(2.4, 2.8, 12, 8);
      const tower = new THREE.Mesh(towerGeo, this.matStoneDark);
      tower.position.set(tx, 6, tz);
      tower.castShadow = true;
      tower.receiveShadow = true;
      this.citadelGroup.add(tower);

      // Overhanging machicolations gallery
      const galleryGeo = new THREE.CylinderGeometry(2.9, 2.4, 1.8, 8);
      const gallery = new THREE.Mesh(galleryGeo, this.matStoneTrim);
      gallery.position.set(tx, 12.2, tz);
      gallery.castShadow = true;
      this.citadelGroup.add(gallery);

      // Conical spire roof with gold finial
      const roofGeo = new THREE.ConeGeometry(2.9, 4, 8);
      const roof = new THREE.Mesh(roofGeo, this.matStoneTrim);
      roof.position.set(tx, 14.8, tz);
      roof.castShadow = true;
      this.citadelGroup.add(roof);

      // Rotating Runic Ring floating around tower
      const ringGeo = new THREE.TorusGeometry(3.4, 0.08, 6, 16);
      ringGeo.rotateX(Math.PI / 2);
      const ring = new THREE.Mesh(ringGeo, this.matRunicGlow);
      ring.position.set(tx, 7.5, tz);
      this.citadelGroup.add(ring);
      this.runicRings.push(ring);

      // Amber Brazier PointLight at each turret
      const brazierLight = new THREE.PointLight(0xffaa22, 2.8, 22);
      brazierLight.position.set(tx, 13.2, tz);
      this.scene.add(brazierLight);
      this.braziers.push(brazierLight);
    });

    this.scene.add(this.citadelGroup);
  }

  _buildCrenellations(cx, topY, cz, widthX, widthZ) {
    const merlonGeo = new THREE.BoxGeometry(1.2, 0.8, 0.6);
    const halfX = widthX / 2;
    const halfZ = widthZ / 2;
    const step = 2.0;

    // North & South edges
    for (let x = -halfX + 0.6; x <= halfX - 0.6; x += step) {
      const mN = new THREE.Mesh(merlonGeo, this.matStoneTrim);
      mN.position.set(cx + x, topY, cz - halfZ);
      this.citadelGroup.add(mN);

      const mS = new THREE.Mesh(merlonGeo, this.matStoneTrim);
      mS.position.set(cx + x, topY, cz + halfZ);
      this.citadelGroup.add(mS);
    }
  }

  _buildVaultCrystalCore() {
    // Hovering Icosahedron/Octahedron Sovereign Capital Crystal
    const crystalGeo = new THREE.OctahedronGeometry(2.2, 0);
    this.vaultCrystal = new THREE.Mesh(crystalGeo, this.matCrystalCore);
    this.vaultCrystal.position.set(0, 16.5, 0);
    this.scene.add(this.vaultCrystal);

    // Inner glowing crystal point light
    this.crystalLight = new THREE.PointLight(0x00ffa3, 3.5, 25);
    this.crystalLight.position.set(0, 16.5, 0);
    this.scene.add(this.crystalLight);
  }

  _buildRisingEmbers() {
    const emberCount = 180;
    const emberGeo = new THREE.BufferGeometry();
    const emberPositions = new Float32Array(emberCount * 3);
    this.emberData = [];

    for (let i = 0; i < emberCount * 3; i += 3) {
      const ex = (Math.random() - 0.5) * 18;
      const ey = 2 + Math.random() * 24;
      const ez = (Math.random() - 0.5) * 18;
      emberPositions[i] = ex;
      emberPositions[i + 1] = ey;
      emberPositions[i + 2] = ez;

      this.emberData.push({
        origX: ex,
        origZ: ez,
        speed: 0.04 + Math.random() * 0.05,
        drift: (Math.random() - 0.5) * 0.02,
      });
    }

    emberGeo.setAttribute('position', new THREE.BufferAttribute(emberPositions, 3));
    const emberMat = new THREE.PointsMaterial({
      color: 0xffaa22,
      size: 0.45,
      transparent: true,
      opacity: 0.85,
    });
    this.embers = new THREE.Points(emberGeo, emberMat);
    this.scene.add(this.embers);
  }

  _setupOrbitalTouchControls() {
    const onPointerDown = (e) => {
      this.isPointerDown = true;
      this.idleDrift = false;
      this.lastPointerX = e.clientX || (e.touches && e.touches[0].clientX) || 0;
      this.lastPointerY = e.clientY || (e.touches && e.touches[0].clientY) || 0;
    };

    const onPointerMove = (e) => {
      if (!this.isPointerDown) return;
      const x = e.clientX || (e.touches && e.touches[0].clientX) || 0;
      const y = e.clientY || (e.touches && e.touches[0].clientY) || 0;
      const dx = x - this.lastPointerX;
      const dy = y - this.lastPointerY;
      this.lastPointerX = x;
      this.lastPointerY = y;

      this.orbitTheta -= dx * 0.008;
      this.orbitPhi = Math.max(0.25, Math.min(1.25, this.orbitPhi - dy * 0.008));
      this._updateCameraPosition();
    };

    const onPointerUp = () => {
      this.isPointerDown = false;
      setTimeout(() => {
        if (!this.isPointerDown) this.idleDrift = true;
      }, 4000);
    };

    this.canvas.addEventListener('pointerdown', onPointerDown);
    window.addEventListener('pointermove', onPointerMove);
    window.addEventListener('pointerup', onPointerUp);

    // Pinch-to-zoom for mobile
    let lastDist = 0;
    this.canvas.addEventListener('touchmove', (e) => {
      if (e.touches.length === 2) {
        const d = Math.hypot(
          e.touches[0].clientX - e.touches[1].clientX,
          e.touches[0].clientY - e.touches[1].clientY
        );
        if (lastDist > 0) {
          const delta = (d - lastDist) * 0.1;
          this.orbitRadius = Math.max(20, Math.min(75, this.orbitRadius - delta));
          this._updateCameraPosition();
        }
        lastDist = d;
      }
    });
    this.canvas.addEventListener('touchend', () => {
      lastDist = 0;
    });
  }

  setCrystalState(mode = 'normal') {
    if (!this.vaultCrystal) return;
    if (mode === 'fade_squeeze') {
      this.matCrystalCore.color.setHex(0xff3b30);
      this.matCrystalCore.emissive.setHex(0xff3b30);
      this.crystalLight.color.setHex(0xff3b30);
    } else if (mode === 'scan') {
      this.matCrystalCore.color.setHex(0xffb800);
      this.matCrystalCore.emissive.setHex(0xffb800);
      this.crystalLight.color.setHex(0xffb800);
    } else {
      this.matCrystalCore.color.setHex(0x00ffa3);
      this.matCrystalCore.emissive.setHex(0x00ffa3);
      this.crystalLight.color.setHex(0x00ffa3);
    }
  }

  triggerScreenShake(intensity = 1.0) {
    this.shakeIntensity = intensity;
  }

  render(time) {
    // Gentle idle camera drift
    if (this.idleDrift && !this.isPointerDown) {
      this.orbitTheta += 0.002;
      this._updateCameraPosition();
    }

    // Hover and rotate Vault Crystal Core
    if (this.vaultCrystal) {
      this.vaultCrystal.rotation.y = time * 0.8;
      this.vaultCrystal.rotation.z = Math.sin(time * 1.2) * 0.2;
      this.vaultCrystal.position.y = 16.5 + Math.sin(time * 2.0) * 0.6;
      this.crystalLight.position.y = this.vaultCrystal.position.y;
    }

    // Rotate Tower Runic Rings
    this.runicRings.forEach((ring, idx) => {
      ring.rotation.z = -time * (0.6 + idx * 0.1);
    });

    // Animate Rising Embers
    if (this.embers) {
      const pos = this.embers.geometry.attributes.position;
      for (let i = 0; i < this.emberData.length; i++) {
        const d = this.emberData[i];
        let y = pos.getY(i) + d.speed;
        if (y > 32) y = 2;
        pos.setY(i, y);
        pos.setX(i, d.origX + Math.sin(time * 2 + i) * 0.8);
      }
      pos.needsUpdate = true;
    }

    // Flicker Amber Braziers
    this.braziers.forEach((l, idx) => {
      l.intensity = 2.4 + Math.sin(time * 9 + idx) * 0.6 + Math.cos(time * 14 + idx) * 0.4;
    });

    // Screen-shake decay
    if (this.shakeIntensity > 0.01) {
      this.camera.position.x += (Math.random() - 0.5) * this.shakeIntensity;
      this.camera.position.y += (Math.random() - 0.5) * this.shakeIntensity;
      this.shakeIntensity *= 0.86;
    }

    this.renderer.render(this.scene, this.camera);
  }
}
