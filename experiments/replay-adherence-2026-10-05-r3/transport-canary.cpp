// Link the pinned server-common object used by /apply-template, without a server.
// No context or decode call exists here: the neural candles stay unlit.
#include "server-common.h"
#include <fstream>
#include <iostream>
#include <iterator>

int main(int argc, char ** argv) {
    if (argc != 2) {
        std::cerr << "Usage: transport-canary.exe model.gguf; JSON cases on stdin\n";
        return 2;
    }
    llama_model * model = nullptr;
    try {
        const std::string input((std::istreambuf_iterator<char>(std::cin)), {});
        const auto cases = json::parse(input);
        if (!cases.is_array() || cases.size() > 32) {
            throw std::invalid_argument("Expected at most 32 bounded cases");
        }
        llama_backend_init();
        auto params = llama_model_default_params();
        params.vocab_only = true;
        params.n_gpu_layers = 0;
        params.load_mtp = false;
        model = llama_model_load_from_file(argv[1], params);
        if (!model) {
            throw std::runtime_error("Vocabulary-only model load failed");
        }
        const auto * vocab = llama_model_get_vocab(model);
        const common_params defaults{};
        server_chat_params options{};
        options.use_jinja = true;
        options.prefill_assistant = defaults.prefill_assistant;
        options.reasoning_format = defaults.reasoning_format;
        options.chat_template_kwargs = defaults.default_template_kwargs;
        options.tmpls = common_chat_templates_init(model, "");
        options.enable_thinking = true;
        options.reasoning_budget = defaults.sampling.reasoning_budget_tokens;
        options.reasoning_budget_message = defaults.sampling.reasoning_budget_message;
        json rows = json::array();
        for (const auto & item : cases) {
            json row = {{"id", item.at("id")}};
            try {
                auto body = item.at("body");
                std::vector<raw_buffer> files;
                auto native = oaicompat_chat_params_parse(body, options, files);
                if (!files.empty()) {
                    throw std::runtime_error("Text-only fixture produced media");
                }
                const auto prompt = native.at("prompt").get<std::string>();
                if (prompt.size() > 8 * 1024 * 1024) {
                    throw std::runtime_error("Prompt byte budget exceeded");
                }
                std::vector<llama_token> tokens(prompt.size() + 16);
                const int count = llama_tokenize(vocab, prompt.data(), (int)prompt.size(),
                                                tokens.data(), (int)tokens.size(), true, true);
                if (count <= 0) {
                    throw std::runtime_error("Native tokenizer failed");
                }
                tokens.resize(count);
                row["status"] = "PASS";
                row["render"] = json{{"prompt", prompt}, {"e03_native_params", native}};
                row["tokens"] = tokens;
            } catch (const std::exception & error) {
                row["status"] = "ERROR";
                row["error"] = error.what();
            }
            rows.push_back(row);
        }
        json result = {{"kind", "PINNED_NATIVE_TEMPLATE_TOKENIZER_CANARY"},
                       {"vocab_only", true}, {"n_gpu_layers", 0}, {"load_mtp", false},
                       {"model_contexts", 0}, {"generation_requests", 0},
                       {"version", llama_version()}, {"rows", rows}};
        std::cout << result.dump() << std::endl;
        options.tmpls.reset();
        llama_model_free(model);
        llama_backend_free();
        return 0;
    } catch (const std::exception & error) {
        std::cerr << error.what() << std::endl;
        if (model) {
            llama_model_free(model);
        }
        llama_backend_free();
        return 2;
    }
}
