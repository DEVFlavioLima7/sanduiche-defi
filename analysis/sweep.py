"""Varredura de parametros do ataque sanduiche em AMM de produto constante.
Replica em Python (aritmetica inteira) o contrato SimpleAMM.sol (taxa 0,3%).
Versao 2: graficos com varias linhas (tamanhos da vitima e valores de slippage)."""
import csv
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

E18 = 10**18
R0 = R1 = 1_000_000 * E18          # liquidez inicial (igual ao script da Sepolia)

VICTIMS = [5_000, 10_000, 25_000, 50_000, 100_000, 200_000]   # troca da vitima (TKA)
SLIPS = [0.005, 0.01, 0.02, 0.05, 0.10]                        # tolerancia de slippage
SLIPS_FINO = [0.001, 0.0025, 0.005, 0.01, 0.02, 0.03, 0.05, 0.10]
VICTIMS_EXP1 = [1_000] + VICTIMS


def amount_out(a_in, r_in, r_out):
    fee = a_in * 997
    return fee * r_out // (r_in * 1000 + fee)


def sandwich(victim_in, attacker_in, slippage, r0=R0, r1=R1):
    """Retorna dict com resultado. Tokens em unidades inteiras de 1e18."""
    v_in, a_in = victim_in * E18, attacker_in * E18
    fair = amount_out(v_in, r0, r1)
    min_out = fair * int(round((1 - slippage) * 10000)) // 10000
    got_b = amount_out(a_in, r0, r1) if a_in > 0 else 0            # 1) front-run
    r0a, r1a = r0 + a_in, r1 - got_b
    v_out = amount_out(v_in, r0a, r1a)                              # 2) vitima
    if v_out < min_out:
        return dict(ok=False, fair=fair / E18, victim_out=0, loss=0, loss_pct=0, profit=0)
    r0b, r1b = r0a + v_in, r1a - v_out
    back_a = amount_out(got_b, r1b, r0b) if got_b > 0 else 0       # 3) back-run
    profit = back_a - a_in
    loss = fair - v_out
    return dict(ok=True, fair=fair / E18, victim_out=v_out / E18, loss=loss / E18,
                loss_pct=100 * loss / fair, profit=profit / E18)


def best_attack(victim_in, slippage, max_cap=600_000, step=100):
    """Capital do atacante que maximiza o lucro respeitando o slippage da vitima."""
    best = (0, dict(ok=True, profit=0, loss=0, loss_pct=0, fair=0, victim_out=0))
    lo_fail = None
    for a in range(step, max_cap + 1, step):
        r = sandwich(victim_in, a, slippage)
        if not r["ok"]:
            lo_fail = a
            break
        if r["profit"] > best[1]["profit"]:
            best = (a, r)
    return best


def save_csv(name, rows):
    with open(name, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)


def fmt_k(v):
    return f"{v // 1000}k"


def main():
    out = os.path.dirname(os.path.abspath(__file__))
    v = sandwich(50_000, 20_000, 0.05)
    print("VALIDACAO (Sepolia): vitima recebeu %.2f TKB | atacante lucro %.2f TKA"
          % (v["victim_out"], v["profit"]))
    print("  esperado on-chain: 45684.37 TKB | 1855.67 TKA")

    # ---------- Exp 1: tamanho da troca (linhas = slippage)
    rows1 = []
    for sl in SLIPS:
        for s in VICTIMS_EXP1:
            a, r = best_attack(s, sl)
            rows1.append(dict(slippage_pct=sl * 100, victim_in=s, attacker_opt=a,
                              profit=round(r["profit"], 2), loss=round(r["loss"], 2),
                              loss_pct=round(r["loss_pct"], 3)))
    save_csv(os.path.join(out, "exp1_tamanho.csv"), rows1)

    fig, ax = plt.subplots(1, 2, figsize=(11, 4.2))
    for sl in SLIPS:
        pts = [r for r in rows1 if r["slippage_pct"] == sl * 100 and r["profit"] > 0]
        ax[0].plot([r["victim_in"] for r in pts], [r["profit"] for r in pts], "o-", label=f"slippage {sl*100:g}%")
        ax[1].plot([r["victim_in"] for r in pts], [r["attacker_opt"] for r in pts], "o-", label=f"slippage {sl*100:g}%")
    for a_ in ax:
        a_.set_xscale("log"); a_.set_yscale("log"); a_.set_xlabel("Troca da vitima (TKA)"); a_.grid(alpha=.3)
    ax[0].set_ylabel("Lucro bruto maximo do atacante (TKA)")
    ax[1].set_ylabel("Capital otimo do atacante (TKA)")
    ax[0].legend(fontsize=8)
    fig.suptitle("Exp. 1: tamanho da troca da vitima, uma linha por slippage (1k TKA nao da lucro)")
    fig.tight_layout(); fig.savefig(os.path.join(out, "exp1_tamanho.png"), dpi=200); plt.close(fig)

    # ---------- Exp 2: slippage (linhas = tamanho da vitima)
    rows2 = []
    for s in VICTIMS:
        for sl in SLIPS_FINO:
            a, r = best_attack(s, sl)
            rows2.append(dict(victim_in=s, slippage_pct=sl * 100, attacker_opt=a,
                              profit=round(r["profit"], 2), loss=round(r["loss"], 2),
                              loss_pct=round(r["loss_pct"], 3)))
    save_csv(os.path.join(out, "exp2_slippage.csv"), rows2)

    fig, ax = plt.subplots(1, 2, figsize=(11, 4.2))
    for s in VICTIMS:
        pts = [r for r in rows2 if r["victim_in"] == s]
        ax[0].plot([r["slippage_pct"] for r in pts], [r["profit"] for r in pts], "o-", label=f"vitima {fmt_k(s)}")
        ax[1].plot([r["slippage_pct"] for r in pts], [r["loss_pct"] for r in pts], "o-", label=f"vitima {fmt_k(s)}")
    ax[1].plot([0.1, 10], [0.1, 10], "k--", lw=1, label="perda = slippage")
    for a_ in ax:
        a_.set_xscale("log"); a_.set_xlabel("Tolerancia de slippage da vitima (%)"); a_.grid(alpha=.3)
    ax[0].set_yscale("log"); ax[0].set_ylabel("Lucro bruto maximo do atacante (TKA)")
    ax[1].set_yscale("log"); ax[1].set_ylabel("Prejuizo da vitima (%)")
    ax[0].legend(fontsize=8); ax[1].legend(fontsize=8)
    fig.suptitle("Exp. 2: tolerancia de slippage, uma linha por tamanho de troca da vitima")
    fig.tight_layout(); fig.savefig(os.path.join(out, "exp2_slippage.png"), dpi=200); plt.close(fig)

    # ---------- Exp 3: capital do atacante
    caps = list(range(1_000, 150_001, 1_000))
    rows3 = []
    fig, ax = plt.subplots(1, 2, figsize=(11, 4.2))
    for s in VICTIMS:                                   # painel A: linhas = vitima (slippage 5%)
        xs, ys, fail = [], [], None
        for c in caps:
            r = sandwich(s, c, 0.05)
            rows3.append(dict(grupo="vitima", victim_in=s, slippage_pct=5, attacker_in=c,
                              ok=int(r["ok"]), profit=round(r["profit"], 2)))
            if r["ok"]:
                xs.append(c); ys.append(r["profit"])
            else:
                fail = c; break
        line, = ax[0].plot(xs, ys, "-", label=f"vitima {fmt_k(s)}")
        if fail:
            ax[0].plot([fail], [ys[-1]], "x", color=line.get_color(), ms=8)
    for sl in SLIPS:                                    # painel B: linhas = slippage (vitima 50k)
        xs, ys, fail = [], [], None
        for c in caps:
            r = sandwich(50_000, c, sl)
            rows3.append(dict(grupo="slippage", victim_in=50_000, slippage_pct=sl * 100,
                              attacker_in=c, ok=int(r["ok"]), profit=round(r["profit"], 2)))
            if r["ok"]:
                xs.append(c); ys.append(r["profit"])
            else:
                fail = c; break
        line, = ax[1].plot(xs, ys, "-", label=f"slippage {sl*100:g}%")
        if fail:
            ax[1].plot([fail], [ys[-1]], "x", color=line.get_color(), ms=8)
    save_csv(os.path.join(out, "exp3_capital.csv"), rows3)
    for a_ in ax:
        a_.set_xlabel("Capital do atacante (TKA)"); a_.set_ylabel("Lucro bruto (TKA)"); a_.grid(alpha=.3)
        a_.legend(fontsize=8)
    ax[0].set_title("Linhas: tamanho da vitima (slippage 5%)", fontsize=9)
    ax[1].set_title("Linhas: slippage (vitima 50k)", fontsize=9)
    fig.suptitle("Exp. 3: capital do atacante (x = a vitima reverte e o ataque falha)")
    fig.tight_layout(); fig.savefig(os.path.join(out, "exp3_capital.png"), dpi=200); plt.close(fig)

    # ---------- resumo no terminal
    print("\nEXP1 tamanho x slippage (lucro | capital otimo)")
    print("slippage " + " ".join(f"{fmt_k(s):>14}" for s in VICTIMS_EXP1))
    for sl in SLIPS:
        pts = {r["victim_in"]: r for r in rows1 if r["slippage_pct"] == sl * 100}
        print(f"{sl*100:>6g}%  " + " ".join(f"{pts[s]['profit']:>8.1f}|{pts[s]['attacker_opt']//1000:>4}k" for s in VICTIMS_EXP1))
    print("\nEXP2 slippage x vitima (lucro maximo | perda %)")
    print("slippage " + " ".join(f"{fmt_k(s):>14}" for s in VICTIMS))
    for sl in SLIPS_FINO:
        pts = {r["victim_in"]: r for r in rows2 if r["slippage_pct"] == sl * 100}
        print(f"{sl*100:>6g}%  " + " ".join(f"{pts[s]['profit']:>8.1f}|{pts[s]['loss_pct']:>5.2f}" for s in VICTIMS))
    print("\nEXP3 ponto em que a vitima reverte / capital otimo (slippage 5%)")
    for s in VICTIMS:
        ok = [r for r in rows3 if r["grupo"] == "vitima" and r["victim_in"] == s and r["ok"]]
        best = max(ok, key=lambda r: r["profit"])
        allr = [r for r in rows3 if r["grupo"] == "vitima" and r["victim_in"] == s]
        fail = next((r["attacker_in"] for r in allr if not r["ok"]), None)
        print(f"vitima {fmt_k(s):>5}: melhor capital {best['attacker_in']:>6} lucro {best['profit']:>9.2f} | reverte em {fail}")
    print("\nEXP3 por slippage (vitima 50k)")
    for sl in SLIPS:
        allr = [r for r in rows3 if r["grupo"] == "slippage" and r["slippage_pct"] == sl * 100]
        ok = [r for r in allr if r["ok"]]
        best = max(ok, key=lambda r: r["profit"])
        fail = next((r["attacker_in"] for r in allr if not r["ok"]), None)
        print(f"slippage {sl*100:>4g}%: melhor capital {best['attacker_in']:>6} lucro {best['profit']:>9.2f} | reverte em {fail}")


if __name__ == "__main__":
    main()
