import SwiftUI

// Normalized to the 64-point Pipnik icon, including the little helmet ears.
private func helmet() -> Path {
    var p = Path()
    p.move(to: CGPoint(x: 9, y: 6))
    p.addQuadCurve(to: CGPoint(x: 13, y: 5), control: CGPoint(x: 10, y: 3))
    for point in [CGPoint(x: 23, y: 13), CGPoint(x: 41, y: 13), CGPoint(x: 51, y: 5)] { p.addLine(to: point) }
    p.addQuadCurve(to: CGPoint(x: 55, y: 6), control: CGPoint(x: 54, y: 3))
    p.addLine(to: CGPoint(x: 57, y: 26))
    p.addQuadCurve(to: CGPoint(x: 60, y: 40), control: CGPoint(x: 60, y: 32))
    p.addCurve(to: CGPoint(x: 32, y: 61), control1: CGPoint(x: 60, y: 53), control2: CGPoint(x: 50, y: 61))
    p.addCurve(to: CGPoint(x: 4, y: 40), control1: CGPoint(x: 14, y: 61), control2: CGPoint(x: 4, y: 53))
    p.addQuadCurve(to: CGPoint(x: 7, y: 26), control: CGPoint(x: 4, y: 32))
    p.closeSubpath()
    return p
}

func menuIcon(waiting: Bool) -> NSImage {
    let icon = NSImage(size: NSSize(width: waiting ? 25 : 18, height: 18), flipped: true) { _ in
        guard let ctx = NSGraphicsContext.current?.cgContext else { return false }
        ctx.scaleBy(x: 18/64, y: 18/64)
        ctx.addPath(helmet().cgPath)
        ctx.fillPath()
        ctx.setBlendMode(.clear)
        ctx.addPath(CGPath(roundedRect: CGRect(x: 11, y: 22, width: 42, height: 30),
                           cornerWidth: 14, cornerHeight: 14, transform: nil))
        ctx.fillPath()
        ctx.setBlendMode(.normal)
        for x in waiting ? [20, 36, 69] : [20, 36] {
            ctx.addPath(CGPath(roundedRect: CGRect(x: x, y: x == 69 ? 10 : 29, width: 8,
                                                  height: x == 69 ? 27 : 16),
                               cornerWidth: 4, cornerHeight: 4, transform: nil))
            ctx.fillPath()
        }
        if waiting { ctx.fillEllipse(in: CGRect(x: 68, y: 42, width: 10, height: 10)) }
        return true
    }
    icon.isTemplate = true
    return icon
}

struct Pip: View {
    let coat: String
    let hat: Int
    let waiting: Bool
    let busy: Bool
    let happy: Bool
    @Environment(\.accessibilityReduceMotion) private var reduce
    private var fur: Color { Self.color(coat) }
    static func color(_ coat: String) -> Color {
        switch coat {
        case "mint": return .mint
        case "rose": return Color(red: 1, green: 0.65, blue: 0.8)
        case "midnight": return Color(red: 0.42, green: 0.45, blue: 0.76)
        case "ginger": return .orange
        case "gold": return .yellow
        default: return Color(red: 0.93, green: 0.94, blue: 1)
        }
    }

    var body: some View {
        TimelineView(.animation(minimumInterval: 1/20, paused: reduce)) { tick in
            let t = reduce ? 0.0 : tick.date.timeIntervalSinceReferenceDate
            Canvas { context, size in
                context.scaleBy(x: size.width / 84, y: size.height / 84)
                context.translateBy(x: 10, y: 5 + 2 * sin(t * 2.5) - (happy ? 4 : 0))
                let ink = Color(red: 0.09, green: 0.11, blue: 0.2)
                let light = waiting ? Color.orange : Color(red: 0.36, green: 0.95, blue: 0.81)
                func pill(_ x: Double, _ y: Double, _ w: Double, _ h: Double, _ color: Color) {
                    let rect = CGRect(x: x, y: y, width: w, height: h)
                    context.fill(Path(roundedRect: rect, cornerRadius: h/2), with: .color(color))
                }
                var tail = Path()
                tail.move(to: CGPoint(x: 43, y: 65))
                tail.addQuadCurve(to: CGPoint(x: 68, y: 48 + 5 * sin(t * 4)), control: CGPoint(x: 70, y: 74))
                context.stroke(tail, with: .color(fur), style: StrokeStyle(lineWidth: 7, lineCap: .round))
                pill(14, 46, 36, 27, fur)
                pill(16, 54, 32, 10, light)
                context.fill(helmet(), with: .linearGradient(Gradient(colors: [fur, fur, fur.opacity(0.78)]),
                                                             startPoint: .zero, endPoint: CGPoint(x: 0, y: 61)))
                // Hat numbers are shared with companion.py.
                if hat == 2 {
                    var band = Path()
                    band.move(to: CGPoint(x: 4, y: 33))
                    band.addCurve(to: CGPoint(x: 60, y: 33), control1: CGPoint(x: 4, y: -3),
                                  control2: CGPoint(x: 60, y: -3))
                    context.stroke(band, with: .color(ink), lineWidth: 4)
                    for x in [0.0, 55.0] {
                        pill(x, 28, 9, 18, ink)
                        pill(x + 2, 32, 5, 10, light)
                    }
                } else if hat == 1 {
                    for x in [17.0, 33.0] { pill(x, 57, 14, 10, .pink) }
                    pill(28, 58, 8, 8, .red)
                } else if hat == 3 {
                    pill(16, 2, 32, 17, .orange)
                    pill(13, 12, 38, 7, .yellow)
                } else if hat == 5 {
                    var crown = context.resolve(Image(systemName: "crown.fill"))
                    crown.shading = .color(.yellow)
                    context.draw(crown, in: CGRect(x: 18, y: 2, width: 28, height: 17))
                } else if [4, 6, 7].contains(hat) {
                    var cap = Path()
                    cap.move(to: CGPoint(x: 16, y: 16))
                    cap.addLine(to: CGPoint(x: 35, y: 0))
                    cap.addLine(to: CGPoint(x: 48, y: 16))
                    cap.closeSubpath()
                    context.fill(cap, with: .color(hat == 6 ? .red : .purple))
                    pill(14, 13, 36, 5, hat == 6 ? .white : .yellow)
                    pill(32, -2, 6, 6, .white)
                }
                pill(11, 23, 42, 28, ink)
                let blink = t.truncatingRemainder(dividingBy: 4.2) > 4
                for x in [20.0, 36.0] {
                    if happy {
                        var eye = Path()
                        eye.move(to: CGPoint(x: x, y: 38))
                        eye.addQuadCurve(to: CGPoint(x: x + 8, y: 38), control: CGPoint(x: x + 4, y: 29))
                        context.stroke(eye, with: .color(light), style: StrokeStyle(lineWidth: 3, lineCap: .round))
                    } else {
                        pill(x + (busy ? 2 * sin(t * 3) : 0), blink ? 36 : 30, 8, blink ? 2 : 14, light)
                    }
                    pill(x == 20 ? 10 : 40, 62, 14, 10, fur)
                }
                if happy {
                    for x in [16.0, 40.0] { pill(x, 42, 7, 3, .pink) }
                    context.draw(Text("♥").font(.system(size: 12)).foregroundColor(.pink), at: CGPoint(x: 0, y: 12 + sin(t * 4)))
                    context.draw(Text("♥").font(.system(size: 18)).foregroundColor(.pink), at: CGPoint(x: 65, y: 10))
                }
            }
        }
    }
}

struct Orbit: View {
    let happy: Bool
    let showPad: Bool
    var body: some View {
        Canvas { ctx, size in
            let w = size.width, h = size.height
            let sky = Path(CGRect(origin: .zero, size: size))
            ctx.fill(sky, with: .linearGradient(Gradient(colors: [
                Color(red: 0.055, green: 0.065, blue: 0.19),
                Color(red: 0.17, green: 0.145, blue: 0.39),
                Color(red: 0.49, green: 0.34, blue: 0.75)
            ]), startPoint: .zero, endPoint: CGPoint(x: 0, y: h)))
            ctx.fill(sky, with: .radialGradient(Gradient(colors: [
                (happy ? Color.pink : .indigo).opacity(0.75), .clear
            ]), center: CGPoint(x: 60, y: 78), startRadius: 0, endRadius: 100))
            for i in 1...92 {
                let x = Double((i * 137) % 359), y = Double((i * i * 31) % 137)
                let r = i % 6 == 0 ? 2.2 : 1.25
                ctx.fill(Path(ellipseIn: CGRect(x: x, y: y, width: r, height: r)),
                         with: .color(.white.opacity(x > 118 && x < w - 64 ? 0.19 : 0.5)))
            }
            for (x,y) in [(16.0,44.0),(103,23),(114,87),(294,15),(w - 23,75)] {
                var star = Path()
                star.move(to: CGPoint(x:x, y:y-4))
                for (dx,dy) in [(1.0,-1.0),(3.5,0),(1,1),(0,4),(-1,1),(-3.5,0),(-1,-1)] {
                    star.addLine(to: CGPoint(x:x+dx, y:y+dy))
                }
                ctx.fill(star, with: .color(.white.opacity(0.85)))
            }
            var planet = ctx
            planet.translateBy(x: w-31, y: 30)
            planet.rotate(by: .degrees(-25))
            let ring = Path(ellipseIn: CGRect(x:-23,y:-4,width:46,height:8))
            planet.stroke(ring, with: .color(.white.opacity(0.55)), lineWidth: 1.6)
            planet.fill(Path(ellipseIn: CGRect(x:-12,y:-12,width:24,height:24)),
                        with: .linearGradient(Gradient(colors: [.orange, .pink, .purple]),
                                              startPoint: CGPoint(x:-6,y:-12), endPoint: CGPoint(x:7,y:11)))
            planet.clip(to: Path(CGRect(x:-25,y:0,width:50,height:8)))
            planet.stroke(ring, with: .color(.white.opacity(0.76)), lineWidth: 1.6)
            for layer in 0...2 {
                var ridge = Path()
                ridge.move(to: CGPoint(x: 0, y: h))
                for i in 0...32 {
                    let x = Double(i) * w / 32
                    let y = h - 21 + Double(layer * 7) + 5 * sin(x/29 + Double(layer)*2)
                    ridge.addLine(to: CGPoint(x: x, y: y - Double((i*7 + layer*3)%9) - max(0,x-w+62)*0.28))
                }
                ridge.addLine(to: CGPoint(x:w,y:h))
                ctx.fill(ridge, with: .color(Color(red:0.065,green:0.065,blue:0.21).opacity(0.42 + Double(layer)*0.23)))
            }
            if showPad {
                for i in 0...1 {
                    let pad = Path(ellipseIn: CGRect(x: 20+i*9,y:112+i*2,width:84-i*18,height:11-i*4))
                    ctx.fill(pad, with: .color(.mint.opacity(0.15)))
                    ctx.stroke(pad, with: .color(.mint.opacity(i == 0 ? 0.35 : 0.92)), lineWidth: 1.2)
                }
            }
        }
    }
}
