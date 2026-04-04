//
//  NoteDetailedView.swift
//  WeNote
//
//  Created by SRI VISHVAESWAR VELLIANGIRI on 04/04/26.
//
import SwiftUI
struct NoteDetailedView: View {
    @Binding var note: Notes
    var body: some View {
        VStack(alignment:.leading){
            TextField("Title", text: $note.title)
                .font(.title)
                .padding(.bottom)
            TextEditor(text: $note.body)
                .font(.body)
                .border(Color.white.opacity(0.5), width: 1)
            
        }
        .padding()
        .navigationTitle(note.title)
    }
}

#Preview {
    @Previewable @State var SampleNotes = Notes(title:"preview",body:"Preview body")
    NoteDetailedView(note:$SampleNotes)
}

