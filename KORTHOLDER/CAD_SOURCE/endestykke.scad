// ============================================================================
//  KORTHOLDER – ENDESTYKKE (parametrisk OpenSCAD-kilde)
// ----------------------------------------------------------------------------
//  Frittstående alternativ til kortholder.py for deg som vil justere
//  endestykket direkte i OpenSCAD (Linux: `sudo apt install openscad`).
//  Geometrien følger nøyaktig samme regler som Python/CadQuery-modellen
//  (kryssjekket: volum og ytre mål, se DOKUMENTASJON/qc_rapport.md).
//
//  Eksport:  openscad -o endestykke_VENSTRE.stl -D 'SIDE="VENSTRE"' endestykke.scad
//            openscad -o endestykke_HOYRE.stl   -D 'SIDE="HOYRE"'   endestykke.scad
//            openscad -o testramme.stl          -D 'SIDE="TEST"'    endestykke.scad
//  Målt platetykkelse:  -D T=5.80
// ============================================================================

/* [Materiale og toleranser] */
T        = 6.00;   // MÅLT tykkelse kryssfiner [mm]  <-- viktigst!
CLR      = 0.20;   // klaring per side i lomma [mm] (PETG 0.20, PLA 0.15)
RELIEF_R = 0.7;    // hjørneavlastning i lomma

/* [Geometri – tverrsnitt] */
THETA  = 20;       // kortvinkel fra loddrett [grader]
C1     = 8;        // kanalbredde fremre rad
LIP1   = 16;       // frontlepp over hylle 1
DU     = 42;       // nivåforskjell mellom radene (langs kortet)
LIP2   = 6;        // midtpanel over hylle 2
D      = 50;       // ryggstø 1 -> ryggstø 2
H2     = 52;       // bakre ryggstø over hylle 2
Z_CLEAR= 5.5;      // tre over bordflaten

/* [Endestykke] */
M          = 5;    // gods rundt treverket i profilet
T_CAP      = 14;   // total tykkelse
POCKET     = 8;    // lommedybde
R_PROFILE  = 4;    // profilavrunding
R_EDGE     = 2;    // avrunding ytterkant
CH_INNER   = 0.6;  // fas innerkant (elefantfot)
CH_POCKET  = 0.5;  // innføringsfas lomme
SPADE_DEPTH= 1.0;  // dybde sparsymbol
FOOT_D     = 8.4;  // lommer for silikonføtter Ø8 (0 = av)
FOOT_DEPTH = 1.0;
ROD_D      = 10;   // skjult stålstang Ø10 (0 = av)
ROD_HOLE_CLR = 0.25;
ROD_HOLE_DEPTH = 8;

/* [Silikonføtter – y-posisjoner fra fremkant av bunnflaten (fra kortholder.py)] */
FOOT_Y = [-3.932, 71.339];  // relativt til profilets referansepunkt

/* [Sparsymbol – posisjon i rotert system (fra kortholder.py)] */
SPADE_W = -27.497; // w-koordinat for symbolets bunn-senter
SPADE_U =   2.357; // u-koordinat
SPADE_H =  39.76;  // høyde

SIDE = "VENSTRE";  // "VENSTRE", "HOYRE", "TEST"
$fn = 48;

// ---------------------------------------------------------------- avledet
s  = sin(THETA);  c = cos(THETA);
z1 = Z_CLEAR + T*(c + s);
uFb  = (Z_CLEAR - z1 - C1*s)/c;
uR2b = (Z_CLEAR - z1 + (D+T)*s)/c;
y1 = 0;  // posisjon spiller ingen rolle for delen

// paneler [w0,w1,u0,u1]
PANELS = [
  [C1, C1+T, uFb, LIP1],        // F
  [0, C1, -T, 0],               // S1
  [-T, 0, -T, DU+LIP2],         // R1
  [-D, -T, DU-T, DU],           // S2
  [-D-T, -D, uR2b, DU+H2]       // R2
];
function W(w,u) = [y1 + u*s - w*c, z1 + u*c + w*s];
function corners(p) = [W(p[0],p[2]), W(p[1],p[2]), W(p[1],p[3]), W(p[0],p[3])];

// konvekse hjørner av tre-unionen (trenger avlastning)
CONVEX = [
  W(C1,uFb), W(C1+T,uFb), W(C1+T,LIP1), W(C1,LIP1),     // F
  W(-T,-T), W(-T,DU+LIP2), W(0,DU+LIP2),                // R1
  W(-D-T,uR2b), W(-D,uR2b), W(-D,DU+H2), W(-D-T,DU+H2)  // R2
];

module section() { for (p = PANELS) polygon(corners(p)); }

module underfill() {
  for (p = PANELS) {
    k = corners(p);
    ys = [for (q = k) q[0]];
    hull() { polygon(k); translate([min(ys), 0]) square([max(ys) - min(ys), 0.01]); }
  }
}

module profile_sharp() {
  intersection() {
    union() { offset(delta = M) section(); underfill(); }
    translate([-500, 0]) square([1000, 1000]);
  }
}
module profile() {
  offset(r = -R_PROFILE) offset(r = 2*R_PROFILE) offset(r = -R_PROFILE) profile_sharp();
}

module pocket2d(extra = 0) {
  offset(delta = CLR + extra) section();
  for (q = CONVEX) translate(q) circle(r = RELIEF_R + extra, $fn = 16);
}

// stang: lavest mulig, 2.2 mm luft til R1 (samme regel som kortholder.py)
rh = ROD_D/2 + ROD_HOLE_CLR;
rr = ROD_D/2 + 2.2;
z_rod = rh + 3;
y_line = y1 + (s*(z_rod - z1) + T + rr)/c;
u_line = s*(y_line - y1) + c*(z_rod - z1);
A = W(-T, -T);
y_rod = (u_line >= -T) ? y_line : A[0] + sqrt(max(rr*rr - pow(z_rod - A[1], 2), 0));

// sparsymbol (invertert hjerte + stilk)
function heart(t) = [16*pow(sin(t),3), -(13*cos(t) - 5*cos(2*t) - 2*cos(3*t) - cos(4*t))];
HEART = [for (i = [0:359]) heart(i)];
HEART_Y0 = min([for (p = HEART) p[1]]);   // underkant av hjertet (lobene)
HEART_Y1 = max([for (p = HEART) p[1]]);   // spissen
STEM_TOP = HEART_Y0 + 6;  STEM_BOT = HEART_Y0 - 9;
STEM = [for (k = [0:29]) let(kk = k/29) [-(1.3 + 5.7*pow(kk, 2.2)), STEM_TOP - (STEM_TOP - STEM_BOT)*kk]];
module spade_raw() {
  offset(r = -0.3) offset(r = 0.3) union() {
    polygon(HEART);
    polygon(concat(STEM, [for (i = [29:-1:0]) [-STEM[i][0], STEM[i][1]]]));
  }
}
SP_Y0 = STEM_BOT; SP_H0 = HEART_Y1 - STEM_BOT;
module spade2d() {
  P = W(SPADE_W, SPADE_U);
  sc = SPADE_H / SP_H0;
  translate(P) scale([sc, sc]) translate([0, -SP_Y0]) spade_raw();
}

// ------------------------------------------------------------- 3D endestykke
module rounded_slab() {
  // ytterkant: kvartsirkel R_EDGE i 10 trinn (= lagtykkelse 0.2 mm)
  n = 10;
  for (i = [0:n-1]) {
    z0 = i*R_EDGE/n; dz = R_EDGE/n;
    inset = R_EDGE - sqrt(R_EDGE*R_EDGE - pow(R_EDGE - (z0 + dz), 2));
    translate([0, 0, z0]) linear_extrude(dz + 0.001) offset(delta = -inset) profile();
  }
  translate([0, 0, R_EDGE]) linear_extrude(T_CAP - R_EDGE - CH_INNER) profile();
  // innerkant: fas CH_INNER i 3 trinn
  for (i = [0:2]) translate([0, 0, T_CAP - CH_INNER + i*CH_INNER/3])
    linear_extrude(CH_INNER/3 + 0.001) offset(delta = -(i+1)*CH_INNER/3) profile();
}

module cap() {
  // lokal z = x i sammenstillingen (0 = ytterflate, T_CAP = innerflate)
  difference() {
    rounded_slab();
    translate([0, 0, T_CAP - POCKET]) linear_extrude(POCKET + 1) pocket2d();
    translate([0, 0, T_CAP - CH_POCKET/2]) linear_extrude(1) pocket2d(CH_POCKET);
    translate([0, 0, T_CAP - CH_POCKET])   linear_extrude(1) pocket2d(CH_POCKET/2);
    if (ROD_D > 0) translate([y_rod, z_rod, T_CAP - ROD_HOLE_DEPTH]) cylinder(r = rh, h = ROD_HOLE_DEPTH + 1);
    translate([0, 0, -0.01]) linear_extrude(SPADE_DEPTH + 0.01) spade2d();
    if (FOOT_D > 0) for (yy = FOOT_Y) translate([yy, -0.01, T_CAP/2]) rotate([-90,0,0]) cylinder(d = FOOT_D, h = FOOT_DEPTH + 0.01);
  }
}

module testframe() {
  difference() {
    linear_extrude(7.2) offset(r = 3) pocket2d();
    translate([0, 0, 1.2]) linear_extrude(7) pocket2d();
  }
}

// Orientering = printorientering: innerflaten (lomma) ned mot platen
// (VENSTRE = rotasjon, HOYRE = speiling -> to speilvendte deler)
if (SIDE == "VENSTRE")      translate([0,0,T_CAP]) rotate([180,0,0]) cap();
else if (SIDE == "HOYRE")   translate([0,0,T_CAP]) mirror([0,0,1]) cap();
else if (SIDE == "TEST")    testframe();
