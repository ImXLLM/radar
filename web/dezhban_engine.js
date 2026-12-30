/**
 * KAIROS-DEZHBAN // PROCEDURAL 3D CITADEL WORLD ENGINE (web/dezhban_engine.js)
 * Adapted from ImXLLM/dezhban-arda & ImXLLM/mairon.
 * 
 * Generates low-poly procedural stone keep, battlements, ramparts, watchtowers,
 * braziers with dynamic flickering point lights, and surrounding crag terrain.
 * Zero external 3D asset downloads (Pure Three.js Procedural Geometry).
 */

import * as THREE from './three.min.js';

export class DezhbanWorldEngine {
  constructor(canvas) {
    this.canvas = canvas;
    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0x07090e);
    this.scene.fog = new THREE.FogExp2(0x07090e, 0.015);

    // Camera setup
    const aspect = canvas.clientWidth / canvas.clientHeight || 1.0;
    this.camera = new THREE.PerspectiveCamera(50, aspect, 0.5, 300);
    this.camera.position.set(0, 18, 38);
    this.camera.lookAt(0, 4, 0);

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

    this.lights = [];
    this.braziers = [];
    this.shakeIntensity = 0.0;

    this._buildAtmosphere();
    this._buildTerrain();
    this._buildCitadel();

    window.addEventListener('resize', () => this.resize());
  }

  resize() {
    const w = this.canvas.clientWidth;
    const h = this.canvas.clientHeight;
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(w, h, false);
  }

  _buildAtmosphere() {
    // Ambient moonlight
    const ambient = new THREE.AmbientLight(0x1a2333, 1.2);
    this.scene.add(ambient);

    // Main directional moon/sun
    const moon = new THREE.DirectionalLight(0x406090, 1.8);
    moon.position.set(25, 45, -20);
    moon.castShadow = true;
    moon.shadow.mapSize.width = 1024;
    moon.shadow.mapSize.height = 1024;
    this.scene.add(moon);

    // Volumetric star particles
    const starCount = 350;
    const starGeo = new THREE.BufferGeometry();
    const starPositions = new Float32Array(starCount * 3);
    for (let i = 0; i < starCount * 3; i += 3) {
      starPositions[i] = (Math.random() - 0.5) * 200;
      starPositions[i + 1] = 20 + Math.random() * 80;
      starPositions[i + 2] = (Math.random() - 0.5) * 200;
    }
    starGeo.setAttribute('position', new THREE.BufferAttribute(starPositions, 3));
    const starMat = new THREE.PointsMaterial({ color: 0x00ffa3, size: 0.6, transparent: true, opacity: 0.8 });
    this.scene.add(new THREE.Points(starGeo, starMat));
  }

  _buildTerrain() {
    // Rocky plateau crag
    const cragGeo = new THREE.CylinderGeometry(22, 28, 6, 16);
    const cragMat = new THREE.MeshStandardMaterial({
      color: 0x111622,
      roughness: 0.9,
      metalness: 0.1,
      flatShading: true,
    });
    const crag = new THREE.Mesh(cragGeo, cragMat);
    crag.position.set(0, -3, 0);
    crag.receiveShadow = true;
    this.scene.add(crag);

    // Surrounding valley ground
    const groundGeo = new THREE.PlaneGeometry(240, 240, 20, 20);
    const groundMat = new THREE.MeshStandardMaterial({
      color: 0x0a0d14,
      roughness: 0.95,
      metalness: 0.05,
      flatShading: true,
    });
    const ground = new THREE.Mesh(groundGeo, groundMat);
    ground.rotation.x = -Math.PI / 2;
    ground.position.y = -6;
    ground.receiveShadow = true;
    this.scene.add(ground);
  }

  _buildCitadel() {
    this.citadelGroup = new THREE.Group();

    const stoneMat = new THREE.MeshStandardMaterial({
      color: 0x1e2738,
      roughness: 0.8,
      metalness: 0.2,
      flatShading: true,
    });
    const accentMat = new THREE.MeshStandardMaterial({
      color: 0x2a364f,
      roughness: 0.7,
      metalness: 0.3,
      flatShading: true,
    });

    // Central Keep
    const keepGeo = new THREE.BoxGeometry(10, 12, 10);
    const keep = new THREE.Mesh(keepGeo, stoneMat);
    keep.position.set(0, 6, 0);
    keep.castShadow = true;
    keep.receiveShadow = true;
    this.citadelGroup.add(keep);

    // Keep Roof Pyramid
    const roofGeo = new THREE.ConeGeometry(7.5, 4, 4);
    const roof = new THREE.Mesh(roofGeo, accentMat);
    roof.position.set(0, 14, 0);
    roof.rotation.y = Math.PI / 4;
    roof.castShadow = true;
    this.citadelGroup.add(roof);

    // 4 Corner Watchtowers
    const towerCoords = [
      [-7, 5, -7],
      [7, 5, -7],
      [-7, 5, 7],
      [7, 5, 7],
    ];
    towerCoords.forEach(([tx, ty, tz]) => {
      const towerGeo = new THREE.CylinderGeometry(2, 2.4, 10, 8);
      const tower = new THREE.Mesh(towerGeo, stoneMat);
      tower.position.set(tx, ty, tz);
      tower.castShadow = true;
      tower.receiveShadow = true;
      this.citadelGroup.add(tower);

      // Crenelated top
      const topGeo = new THREE.CylinderGeometry(2.3, 2, 1.5, 8);
      const top = new THREE.Mesh(topGeo, accentMat);
      top.position.set(tx, ty + 5.5, tz);
      this.citadelGroup.add(top);

      // Glowing Turquoise Brazier
      const bLight = new THREE.PointLight(0x00ffa3, 2.5, 16);
      bLight.position.set(tx, ty + 6.8, tz);
      this.scene.add(bLight);
      this.braziers.push(bLight);
    });

    // Curtain Walls
    const wallNorth = new THREE.Mesh(new THREE.BoxGeometry(14, 5, 1.5), stoneMat);
    wallNorth.position.set(0, 2.5, -7);
    this.citadelGroup.add(wallNorth);

    const wallEast = new THREE.Mesh(new THREE.BoxGeometry(1.5, 5, 14), stoneMat);
    wallEast.position.set(7, 2.5, 0);
    this.citadelGroup.add(wallEast);

    const wallWest = new THREE.Mesh(new THREE.BoxGeometry(1.5, 5, 14), stoneMat);
    wallWest.position.set(-7, 2.5, 0);
    this.citadelGroup.add(wallWest);

    // Front Gate with Arch
    const gateWall = new THREE.Mesh(new THREE.BoxGeometry(14, 5, 1.5), stoneMat);
    gateWall.position.set(0, 2.5, 7);
    this.citadelGroup.add(gateWall);

    this.scene.add(this.citadelGroup);
  }

  triggerScreenShake(intensity = 0.8) {
    this.shakeIntensity = intensity;
  }

  render(time) {
    // Flicker fortress braziers
    this.braziers.forEach((l, idx) => {
      l.intensity = 2.0 + Math.sin(time * 8 + idx) * 0.5 + Math.cos(time * 12 + idx) * 0.3;
    });

    // Screen-shake decay
    if (this.shakeIntensity > 0.01) {
      this.camera.position.x = (Math.random() - 0.5) * this.shakeIntensity;
      this.camera.position.y = 18 + (Math.random() - 0.5) * this.shakeIntensity;
      this.shakeIntensity *= 0.88;
    } else {
      this.camera.position.x = 0;
      this.camera.position.y = 18;
    }

    this.renderer.render(this.scene, this.camera);
  }
}
