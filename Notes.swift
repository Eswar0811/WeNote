//
//  Notes.swift
//  WeNote
//
//  Created by SRI VISHVAESWAR VELLIANGIRI on 04/04/26.
//
import SwiftUI
import Foundation
struct Notes:Identifiable,Hashable{
    let id=UUID()
    var title:String
    var body:String
}
