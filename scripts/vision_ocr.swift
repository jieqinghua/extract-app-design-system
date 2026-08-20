#!/usr/bin/env swift
import Foundation
import ImageIO
import Vision

struct OCRBox: Codable {
    let text: String
    let confidence: Float
    let rawBoundsPx: [String: Double]
}

guard CommandLine.arguments.count == 2 else {
    FileHandle.standardError.write(Data("usage: vision_ocr.swift <image>\n".utf8))
    exit(2)
}
let path = CommandLine.arguments[1]
let url = URL(fileURLWithPath: path)
guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
      let properties = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any],
      let widthNumber = properties[kCGImagePropertyPixelWidth] as? NSNumber,
      let heightNumber = properties[kCGImagePropertyPixelHeight] as? NSNumber else {
    FileHandle.standardError.write(Data("could not read image\n".utf8))
    exit(2)
}

let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
request.usesLanguageCorrection = true
request.recognitionLanguages = ["zh-Hans", "en-US"]
let handler = VNImageRequestHandler(url: url, options: [:])
do {
    try handler.perform([request])
} catch {
    FileHandle.standardError.write(Data("Vision OCR failed: \(error)\n".utf8))
    exit(1)
}

let width = widthNumber.doubleValue
let height = heightNumber.doubleValue
let output: [OCRBox] = (request.results ?? []).compactMap { observation in
    guard let candidate = observation.topCandidates(1).first else { return nil }
    let box = observation.boundingBox
    return OCRBox(
        text: candidate.string,
        confidence: candidate.confidence,
        rawBoundsPx: [
            "x": box.origin.x * width,
            "y": (1.0 - box.origin.y - box.height) * height,
            "width": box.width * width,
            "height": box.height * height,
        ]
    )
}
let encoder = JSONEncoder()
encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
FileHandle.standardOutput.write(try encoder.encode(output))
FileHandle.standardOutput.write(Data("\n".utf8))
