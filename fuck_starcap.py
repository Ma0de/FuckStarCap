import argparse
import math
import random
import sys
import time

import requests

IMG_SIZE = 100


def estimate_target(pixels):
    def intersect(axis):
        lo, hi = -1e18, 1e18
        for p in pixels:
            v = p["v" + axis]
            c = p[axis]
            if abs(v) < 1e-6:
                continue
            a = (c - IMG_SIZE) / v
            b = c / v
            l, h = (a, b) if v > 0 else (b, a)
            if l > lo:
                lo = l
            if h < hi:
                hi = h
        return lo, hi

    xlo, xhi = intersect("x")
    ylo, yhi = intersect("y")
    return {
        "x": (xlo + xhi) / 2.0,
        "y": (ylo + yhi) / 2.0,
        "x_width": xhi - xlo,
        "y_width": yhi - ylo,
        "x_bracket": (xlo, xhi),
        "y_bracket": (ylo, yhi),
    }

def make_trajectory(tx, ty, n_points=120, total_ms=1500.0):
    pts = []
    for i in range(n_points):
        u = i / (n_points - 1)
        s = u * u * (3 - 2 * u)
        pts.append({
            "x": round(tx * s, 3),
            "y": round(ty * s, 3),
            "t": round(total_ms * u),
        })
    for i in range(1, n_points):
        pts[i]["t"] += random.randint(0, 2)
    return pts

class Solver:
    def __init__(self, base_url):
        self.base = base_url.rstrip("/")
        self.sess = requests.Session()

    def get_captcha(self):
        r = self.sess.post(self.base + "/api/captcha/get", timeout=10)
        r.raise_for_status()
        data = r.json()
        return data["pixels"]

    def verify(self, x, y, trajectory):
        r = self.sess.post(
            self.base + "/api/captcha/verify",
            json={"x": x, "y": y, "trajectory": trajectory},
            timeout=10,
        )
        r.raise_for_status()
        return r.json()

    def attempt(self, tx, ty):
        traj = make_trajectory(tx, ty)
        return self.verify(tx, ty, traj)

    def solve(self, verbose=True):
        pixels = self.get_captcha()
        est = estimate_target(pixels)
        if verbose:
            print(f"[*] {len(pixels)} pixels received")
            print(f"[*] target_x bracket = {est['x_bracket']}, width {est['x_width']:.2f}")
            print(f"[*] target_y bracket = {est['y_bracket']}, width {est['y_width']:.2f}")
            print(f"[*] estimate = ({est['x']:.2f}, {est['y']:.2f})")

        res = self.attempt(est["x"], est["y"])
        if res.get("status") == "success":
            return res

        if verbose:
            print(f"[-] direct attempt failed: {res.get('msg')} -> falling back to oracle search")

        candidates = []
        for dx in range(-20, 21, 5):
            for dy in range(-20, 21, 5):
                if dx == 0 and dy == 0:
                    continue
                candidates.append((est["x"] + dx, est["y"] + dy))
        xlo, xhi = est["x_bracket"]
        ylo, yhi = est["y_bracket"]
        if xhi - xlo > 12 or yhi - ylo > 12:
            step = 6.0
            cx = xlo + step / 2
            while cx < xhi:
                cy = ylo + step / 2
                while cy < yhi:
                    candidates.append((cx, cy))
                    cy += step
                cx += step
        random.shuffle(candidates)

        for cx, cy in candidates:
            res = self.attempt(cx, cy)
            msg = res.get("msg", "")
            if res.get("status") == "success":
                return res
            if verbose and "code: 2" in msg or "code: 3" in msg or "code: 4" in msg \
                    or "code: 5" in msg or "code: 6" in msg:
                print(f"[!] trajectory rejected at ({cx:.1f},{cy:.1f}): {msg}")
            time.sleep(0.02)
        return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8")
    ap.add_argument("--rounds", type=int, default=3, help="consecutive successful solves")
    args = ap.parse_args()

    ok = 0
    for i in range(args.rounds):
        print(f"\n=== round {i + 1}/{args.rounds} ===")
        try:
            s = Solver(args.url)
            res = s.solve()
        except requests.RequestException as e:
            print(f"[!] connection error: {e}")
            print("    is the server running?  python PYAS_Verify.py")
            sys.exit(1)
        print(f"[+] {res.get('status', '?').upper()}: {res.get('msg', '')}")
        if res.get("status") == "success":
            ok += 1
    print(f"\n=== result: {ok}/{args.rounds} solved ===")
    sys.exit(0 if ok == args.rounds else 2)


if __name__ == "__main__":
    main()
