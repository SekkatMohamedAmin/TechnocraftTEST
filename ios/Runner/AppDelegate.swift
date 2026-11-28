import Flutter
import UIKit
import Vision

@main
@objc class AppDelegate: FlutterAppDelegate, FlutterImplicitEngineDelegate {
  override func application(
    _ application: UIApplication,
    didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?
  ) -> Bool {
    return super.application(application, didFinishLaunchingWithOptions: launchOptions)
  }

  func didInitializeImplicitFlutterEngine(_ engineBridge: FlutterImplicitEngineBridge) {
    GeneratedPluginRegistrant.register(with: engineBridge.pluginRegistry)
    guard let registrar = engineBridge.pluginRegistry.registrar(forPlugin: "CardText") else { return }
    let channel = FlutterMethodChannel(name: "bea/card_text", binaryMessenger: registrar.messenger())
    channel.setMethodCallHandler { call, result in
      guard call.method == "read" else {
        result(FlutterMethodNotImplemented)
        return
      }
      guard let bytes = call.arguments as? FlutterStandardTypedData else {
        result(FlutterError(code: "INVALID_IMAGE", message: nil, details: nil))
        return
      }
      DispatchQueue.global(qos: .userInitiated).async {
        do {
          let request = VNRecognizeTextRequest()
          request.recognitionLevel = .accurate
          request.usesLanguageCorrection = false
          let supported = try request.supportedRecognitionLanguages()
          let languages = ["fr", "ar", "en"].compactMap { prefix in
            supported.first { $0.hasPrefix(prefix) }
          }
          if !languages.isEmpty { request.recognitionLanguages = languages }
          if #available(iOS 16, *) { request.automaticallyDetectsLanguage = true }
          try VNImageRequestHandler(data: bytes.data).perform([request])
          let lines = (request.results ?? []).compactMap { $0.topCandidates(1).first?.string }
          DispatchQueue.main.async { result(lines) }
        } catch {
          DispatchQueue.main.async {
            result(FlutterError(code: "TEXT_UNAVAILABLE", message: nil, details: nil))
          }
        }
      }
    }
  }
}
