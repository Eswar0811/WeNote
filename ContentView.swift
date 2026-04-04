//
//  ContentView.swift
//  WeNote
//
//  Created by SRI VISHVAESWAR VELLIANGIRI on 04/04/26.
//

import SwiftUI

struct ContentView: View {
    @State private var notes: [Notes] = [
        Notes(title:"Welcome to WeNote!!!", body:"Notes makes Books!!")
    ]
    @State private var selectedNote: Notes?
    var body: some View {
        NavigationSplitView{
            List(selection:$selectedNote){
                ForEach(notes){ note in
                        Text(note.title)
                            .onTapGesture{
                                selectedNote = note
                        }
                            .menuStyle(.borderlessButton)
                            .buttonStyle(.borderedProminent)
                            .accessibilityIdentifier(note.title)
                            .accessibilityValue(note.body)
                            .accessibilitySortPriority(note.title.isEmpty ? 1 : 0)
                            .accessibilityAction(named: "Open Note"){
                               
                            }
                            .tag(note)
                        }
                    }
                
            .navigationTitle(Text("My Notes"))
            .listStyle(.sidebar)
            .frame(minWidth:300)
            .toolbar{
                Button("Write!"){
                    let newNote = Notes(title: "Untitled", body: "")
                    notes.append(newNote)
                    selectedNote=newNote
                    
                }
            }
        } detail: {
            if let note = selectedNote {
                NoteDetailedView(note: binding(for: note))
            } else {
                Text("Select a note")
                    .foregroundColor(.secondary)
            }
        }
    }

    private func binding(for note: Notes) -> Binding<Notes> {
        guard let index = notes.firstIndex(where: { $0.id == note.id }) else {
            fatalError("Note not found")
        }
        return $notes[index]
    }
}



#Preview {
    ContentView()
}
