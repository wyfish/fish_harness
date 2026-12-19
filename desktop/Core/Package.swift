// swift-tools-version:5.9
import PackageDescription

let package = Package(
    name: "FishDesktopCore",
    platforms: [.macOS(.v13)],
    products: [
        .library(name: "FishDesktopCore", targets: ["FishDesktopCore"]),
    ],
    targets: [
        .target(name: "FishDesktopCore", path: "Sources/FishDesktopCore"),
        .testTarget(name: "FishDesktopCoreTests",
                    dependencies: ["FishDesktopCore"],
                    path: "Tests/FishDesktopCoreTests"),
    ]
)
