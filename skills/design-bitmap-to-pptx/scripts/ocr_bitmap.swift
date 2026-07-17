// ocr_bitmap.swift — macOS Vision OCR: 비트맵의 텍스트를 좌표·크기·신뢰도와 함께 실측.
// 사용: swift ocr_bitmap.swift IMG.png
// 출력(줄당 1개, TSV): fx0 fy0 fw fh conf <tab> text [<tab> tlx tly trx try]
//   fx0,fy0 = 좌상단 분수 좌표(이미지 기준, y는 위에서 아래), fw,fh = 분수 폭/높이
//   conf = 인식 신뢰도 0~1 (낮으면 반드시 원본을 눈으로 재확인)
//   tlx tly trx try = 인식 quad 의 좌상단/우상단 코너(정규화, 좌상단 원점) — 회전 감지용.
//     기존 파서는 앞 6컬럼만 읽으므로 하위호환(len>=6). y 는 fy 와 동일하게 위→아래로 뒤집음.
// 언어 프리셋(arg2): 기본 "ko" = 한국어 우선(ko-KR,en-US) / "zh" = 한자 우선(zh-Hant,zh-Hans,en-US).
// ⚠️ 실측(2026-07-12): Vision 단일 패스는 recognitionLanguages 첫 언어가 주 스크립트를 강제해
//   ko-first 면 한자를 못 잡고(智勇德→''/오독), zh-first 면 한글을 못 잡는다. 둘 다 잘하는 순서 없음.
//   → 주 패스는 ko(한국어 무회귀), 한자 블록만 ocr_consensus 가 "zh" 패스로 2차 보완한다.

import Foundation
import Vision
import AppKit

guard CommandLine.arguments.count > 1 else {
    FileHandle.standardError.write("usage: swift ocr_bitmap.swift IMG.png\n".data(using: .utf8)!)
    exit(1)
}
let path = CommandLine.arguments[1]
guard let img = NSImage(contentsOfFile: path),
      let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else {
    FileHandle.standardError.write("cannot load image: \(path)\n".data(using: .utf8)!)
    exit(1)
}

let langMode = CommandLine.arguments.count > 2 ? CommandLine.arguments[2] : "ko"
let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
request.usesLanguageCorrection = true
request.recognitionLanguages =
    langMode == "zh" ? ["zh-Hant", "zh-Hans", "en-US"] : ["ko-KR", "en-US"]

let handler = VNImageRequestHandler(cgImage: cg, options: [:])
do { try handler.perform([request]) } catch {
    FileHandle.standardError.write("vision error: \(error)\n".data(using: .utf8)!)
    exit(1)
}

for obs in request.results ?? [] {
    guard let cand = obs.topCandidates(1).first else { continue }
    let b = obs.boundingBox // Vision: 좌하단 원점, 정규화
    let fx = b.origin.x
    let fy = 1.0 - b.origin.y - b.size.height // 좌상단 원점으로 변환
    // 기울어진 텍스트의 실제 quad 코너(VNRectangleObservation). y 를 좌상단 원점으로 뒤집으면
    // Vision 의 topLeft(작은 x·큰 y)가 시각적 좌상단(작은 x·작은 y')이 되어 명칭이 유지된다.
    let tlx = obs.topLeft.x,  tly = 1.0 - obs.topLeft.y
    let trx = obs.topRight.x, trY = 1.0 - obs.topRight.y
    print(String(format: "%.4f\t%.4f\t%.4f\t%.4f\t%.2f\t%@\t%.4f\t%.4f\t%.4f\t%.4f",
                 fx, fy, b.size.width, b.size.height, cand.confidence, cand.string,
                 tlx, tly, trx, trY))
}
