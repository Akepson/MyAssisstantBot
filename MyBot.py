import ollama


class PersonalAssistant:
    def __init__(self, model='llama3', storage_file='chat_history.json', name='Akepson'):
        self.model = model
        self.name = name  # we define the name here
        #Historics unique in memoric. Nothing is written on the driver.
        self.history = [
            { "role": "system", "content": f"Your name is {self.name}. You are a helpful personal assistant."}

        ]

    def load_history(self):
        if os.path.exists(self.storage_file):
            with open(self.storage_file, 'r') as f:
                return json.load(f)


        return [{"role": "system", "content": f"Your name is {self.name}. You are a helpful personal assistant."}]

    def save_history(self):
        with open(self.storage_file, 'w') as f:
            json.dump(self.history, f, indent=4)

    def chat(self):
        print(f"--- {self.name} is online (Model: {self.model}) ---")
        print("Type 'quit' or 'exit' to stop.\n")

        while True:
            user_input = input("You: ")

            if user_input.lower() in ['quit', 'exit']:
                self.save_history()
                print(f"{self.name}: Goodbye!")
                break

            self.history.append({"role": "user", "content": user_input})

            try:
                response = ollama.chat(model=self.model, messages=self.history)
                assistant_response = response['message']['content']


                print(f"\n{self.name}: {assistant_response}\n")

                self.history.append({"role": "assistant", "content": assistant_response})
                self.save_history()

            except Exception as e:
                print(f"An error occurred: {e}")


if __name__ == "__main__":

    assistant = PersonalAssistant(name='Akepson')
    assistant.chat()
